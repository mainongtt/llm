import openpyxl
from openai import OpenAI
from pymilvus import model as milvus_model
from pymilvus import MilvusClient
from tqdm import tqdm
import os, pathlib
import fitz  # PyMuPDF
from docx import Document
# 步骤 1：解析Excel文件并提取数据
def parse_excel():
    # 打开Excel文件
    workbook = openpyxl.load_workbook('功能点拆分.xlsx')
    # 初始化一个列表来存储所有的结果
    all_results = []
    # 遍历所有工作表
    for sheet_name in workbook.sheetnames:
        if sheet_name.startswith('功能点'):
            sheet = workbook[sheet_name]
            # 动态获取实际有数据的列数
            max_column = max((cell.column for row in sheet.iter_rows(min_row=1, max_row=1) for cell in row if
                              cell.value is not None), default=1)
            # 初始化前一行的值，用于处理合并单元格
            previous_row_values = [None] * max_column
            # 跳过表头
            for row in sheet.iter_rows(min_row=2, values_only=True):
                # 将每行的数据与前一行的数据合并，如果当前单元格为None，则使用前一行的值
                current_row_values = [row[i] if row[i] is not None else previous_row_values[i] for i in
                                      range(max_column)]
                # 更新前一行的值为当前行的值
                previous_row_values = current_row_values
                # 去重处理
                unique_values = list(dict.fromkeys([x for x in current_row_values if x is not None]))  # 去重并去除空值
                # 将去重后的数据用+号连接，然后用#分割
                result = '+'.join(map(str, unique_values)) + '#'
                # 如果结果不为空，则添加到列表中
                if result.strip() != '#':
                    all_results.append(result)
    # 对所有结果进行去重
    unique_all_results = list(dict.fromkeys(all_results))
    workbook.close()
    return unique_all_results

# 步骤 2：将提取的数据存储为文本
def save_to_file(text_lines, output_file):
    with open(output_file, "w") as file:
        file.write("\n".join(text_lines))

# 步骤 3：使用RAG技术生成功能点描述
deepseek_client=[]
def generate_rag_descriptions(api_key, text_lines):
    deepseek_client = OpenAI(
        api_key=api_key,
        base_url="https://api.deepseek.com/v1"
    )
    embedding_model = milvus_model.DefaultEmbeddingFunction()
    test_embedding = embedding_model.encode_queries(["This is a test"])[0]
    embedding_dim = len(test_embedding)
    milvus_client = MilvusClient(uri="http://localhost:19530")
    collection_name = "my_rag_collection_excel"
    if milvus_client.has_collection(collection_name):
        milvus_client.drop_collection(collection_name)
    milvus_client.create_collection(
        collection_name=collection_name,
        dimension=embedding_dim,
        metric_type="IP",
        consistency_level="Strong"
    )
    data = []
    doc_embeddings = embedding_model.encode_documents(text_lines)
    for i, line in enumerate(tqdm(text_lines, desc="Creating embeddings")):
        data.append({"id": i, "vector": doc_embeddings[i], "text": line})
    milvus_client.insert(collection_name=collection_name, data=data)
    return milvus_client, embedding_model

# 步骤 4：生成的功能点质量
def evaluate_rag_quality(api_key,question, n, upload_file: str = None,  upload_top_k: int = 5000):
    milvus_client = MilvusClient(uri="http://localhost:19530")
    embedding_model = milvus_model.DefaultEmbeddingFunction()
    search_res = milvus_client.search(
        collection_name="my_rag_collection_excel",
        data=embedding_model.encode_queries([question]),
        limit=50,
        search_params={"metric_type": "IP", "params": {}},
        output_fields=["text"]
    )
    retrieved_lines_with_distances = [
        (res["entity"]["text"], res["distance"]) for res in search_res[0]
    ]
    context = "\n".join([line_with_distance[0] for line_with_distance in retrieved_lines_with_distances])
    upload_doc_text = ""
    if upload_file and os.path.isfile(upload_file):
        upload_doc_text = parse_upload(upload_file)
        # 如果文档太长，可只取前 upload_top_k 字
        upload_doc_text = upload_doc_text[:upload_top_k]
    # 使用格式化字符串动态插入变量 n
    SYSTEM_PROMPT = f"""
        Human: 你是一个 AI 助手。你能够从提供的上下文段落片段中找到问题的答案，同时你是一个软件功能点分析专家，
        请基于IFPUG（International Function Point Users Group）规则进行功能点分析。
        首先，回忆IFPUG规则：功能点分为EI（外部输入）、EO（外部输出）、EQ（外部查询）、ILF（内部逻辑文件）和
        EIF（外部接口文件），但本次仅关注交易功能（EI、EO、EQ）。EI处理来自外部源的数据输入，EO处理向外部输出的数据（包括计算），EQ处理向外部输出的数据（仅检索，功能点内出现了查询、显示、展示、新增页面等词类别直接为EQ）
    对于给定的需求，请拆分成{n}个功能点
    """
    USER_PROMPT = f"""
    请同时结合以下两部分信息来回答 <question> 里的问题：
    1. 上传参考文档（优先）：
    <upload>
    {upload_doc_text}
    </upload>

    2. 向量库召回片段：
    <context>
    {context}
    </context>

    <question>
    {question}
    </question> 充分发散思维，
    功能点的名称尽可能详细。输出要求：功能点名称：描述性名称； 类别：EI、EO或EQ（严格从这些枚举值选择）；
    重用程度：高、中或低（基于功能通用性）；修改类型：新增或修改（基于是否对现有系统更改）；拆分原因：简要解释为什么该功能点属于所选类别，基于IFPUG规则。
    <context>
    {context}
    </context>
    <question>
    {question}
    </question>
    """
    deepseek_client = OpenAI(
        api_key=api_key,
        base_url="http://127.0.0.1:3000/ollama/v1"
    )
    response = deepseek_client.chat.completions.create(
        model="deepseek-r1:1.5b",
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": USER_PROMPT},
        ],
    )
    return response.choices[0].message.content


def parse_upload(file_path: str) -> str:
    """统一解析 pdf/docx/txt，返回纯文本"""
    suffix = pathlib.Path(file_path).suffix.lower()
    text = ""
    if suffix == ".pdf":
        with fitz.open(file_path) as doc:
            text = "\n".join(page.get_text() for page in doc)
    elif suffix == ".docx":
        doc = Document(file_path)
        text = "\n".join(p.text for p in doc.paragraphs)
    elif suffix == ".txt":
        with open(file_path, encoding="utf-8") as f:
            text = f.read()
    else:
        raise TypeError("仅支持 pdf/docx/txt")
    return text.strip()

# 生成所有可能的查询问题
def generate_queries(question, subsystems, categories, reuse_levels, modification_types, primary_modules, n):
    queries = []
    for i in range(1):
        query = f"{question} + {subsystems[i]} + {categories[i]} + {reuse_levels[i]} + {modification_types[i]} + {primary_modules[i]} + #"
        queries.append(query)
    return queries
# 主函数
def main():
    api_key = "sk-5ee6f84fbbc04120ab27accc0d327253"
    output_file = '../ollam/functional_points.txt'
    upload_file = r"../ollam/grafana_cve_fix.pdf"
    # 定义子系统、分类、重用程度、修改类型、一级模块的列表
    subsystems = "监控模块"
    question = "CRTS25-U-013 CVE-2024-1442 Grafana 权限管理不当漏洞修复" + subsystems
    n = 10
    # # 解析Excel文件并提取数据
    # text_lines = parse_excel()
    # print(f"Extracted {len(text_lines)} functional points.")
    #
    # # 将提取的数据存储为文本
    # save_to_file(text_lines, output_file)
    # print(f"Saved functional points to {output_file}.")
    #
    # # 使用RAG技术查找类似功能点描述
    # milvus_client, embedding_model = generate_rag_descriptions(api_key, text_lines)
    # print("Generated RAG embeddings and inserted into Milvus.")
    # 生成所有可能的查询问题
    rag_description = evaluate_rag_quality(api_key, question, n, upload_file=upload_file, upload_top_k=5000)
    print("Generated RAG description:")
    print(rag_description)

if __name__ == "__main__":
    main()