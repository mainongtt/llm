import openpyxl

# 打开Excel文件
workbook = openpyxl.load_workbook('../ollam/功能点拆分.xlsx')

# 初始化一个列表来存储所有的结果
all_results = []

# 遍历所有工作表
for sheet_name in workbook.sheetnames:
    if sheet_name.startswith('功能点'):
        sheet = workbook[sheet_name]
        # 动态获取实际有数据的列数
        max_column = max((cell.column for row in sheet.iter_rows(min_row=1, max_row=1) for cell in row if cell.value is not None), default=1)
        # 初始化前一行的值，用于处理合并单元格
        previous_row_values = [None] * max_column
        # 跳过表头
        for row in sheet.iter_rows(min_row=2, values_only=True):
            # 将每行的数据与前一行的数据合并，如果当前单元格为None，则使用前一行的值
            current_row_values = [row[i] if row[i] is not None else previous_row_values[i] for i in range(max_column)]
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

# 输出去重后的结果
for result in unique_all_results:
    print(result)

# 关闭工作簿
workbook.close()