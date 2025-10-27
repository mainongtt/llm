import openpyxl
from openai import OpenAI

def parse_excel(file_path):
    workbook = openpyxl.load_workbook(file_path, data_only=True)
    all_instructions = []

    for sheet_name in workbook.sheetnames:
        if sheet_name.startswith('功能点'):
            sheet = workbook[sheet_name]
            print(f"正在处理工作表：{sheet_name}")

            # 初始化前一行的需求值
            previous_demand = None
            for row in sheet.iter_rows(min_row=2, values_only=True):  # 跳过表头
                demand = row[0]  # 需求列是第一列
                function_point = row[1]  # 功能点列是第二列

                # 如果需求列为空，使用前一行的需求值
                if demand is None:
                    demand = previous_demand
                else:
                    previous_demand = demand

                # 如果功能点列不为空，添加到指令列表
                if function_point is not None:
                    all_instructions.append((demand, function_point))

    workbook.close()
    return all_instructions

def generate_instructions(instructions, n):
    SYSTEM_PROMPT = f"""
    Human: 你是一个 AI 助手。你能够从提供的上下文段落片段中找到问题的答案，同时你是一个软件功能点分析专家，请基于IFPUG（International Function Point Users Group）规则进行功能点分析。首先，回忆IFPUG规则：功能点分为EI（外部输入）、EO（外部输出）、EQ（外部查询）、ILF（内部逻辑文件）和EIF（外部接口文件），但本次仅关注交易功能（EI、EO、EQ）。EI处理来自外部源的数据输入，EO处理向外部输出的数据（包括计算），EQ处理向外部输出的数据（仅检索，功能点内出现了查询、显示、展示、新增页面等词类别直接为EQ）
对于给定的需求，请拆分成至少{n}个功能点
    """
    USER_PROMPT_TEMPLATE = """
    请使用以下用 <context> 标签括起来的信息片段来回答用 <question> 标签括起来的问题。最后追加原始回答的中文翻译，并用 <translated>和</translated> 标签标注。
    <context>
    {context}
    </context>
    <question>
    {question}
    </question>
    <translated>
    </translated>
    """

    prompts = []
    for q, a in instructions:
        context = a
        question = q
        user_prompt = USER_PROMPT_TEMPLATE.format(context=context, question=question)
        prompts.append((SYSTEM_PROMPT, user_prompt))

    return prompts



def call_deepseek(prompts, api_key):
    deepseek_client = OpenAI(api_key=api_key, base_url="https://api.deepseek.com/v1")

    results = []
    for system_prompt, user_prompt in prompts:
        try:
            response = deepseek_client.chat.completions.create(
                model="deepseek-chat",
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            )
            results.append(response.choices[0].message.content)
        except Exception as e:
            print(f"调用 DeepSeek API 时出错：{e}")
            results.append("Error")

    return results

def main():
    file_path = '/deppseek/api/功能点拆分.xlsx'
    api_key = "sk-e8916d2c1ee941b8ae03a25bcb77e48c"
    n = 8  # 功能点数量

    # 解析 Excel 文件
    instructions = parse_excel(file_path)
    print(f"从 Excel 文件中提取了 {len(instructions)} 条指令。")

    # 生成指令集
    prompts = generate_instructions(instructions, n)
    print(f"生成了 {len(prompts)} 条指令集。")

    # 调用 DeepSeek API
    results = call_deepseek(prompts, api_key)
    print(f"从 DeepSeek 获取了 {len(results)} 条结果。")

    # 打印结果
    for i, result in enumerate(results):
        print(f"指令 {i+1}:")
        print(result)
        print("-" * 80)

if __name__ == "__main__":
    main()