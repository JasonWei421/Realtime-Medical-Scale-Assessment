# reporter.py
import os
import json
import re
from datetime import datetime
from pathlib import Path

# 第三方库
import openpyxl
from openpyxl.styles import Font, Alignment, Border, Side, PatternFill
from volcenginesdkarkruntime import Ark
from dotenv import load_dotenv  # 🔥 新增：加载环境变量

# ==========================================
# 1. 强制加载 .env 环境变量
# ==========================================
# 寻找当前目录下的 .env 文件并加载
env_path = Path(__file__).parent / '.env'
load_dotenv(dotenv_path=env_path)

ARK_API_KEY = os.getenv("ARK_API_KEY", "")
ARK_MODEL = os.getenv("ARK_MODEL", "ep-m-20260113124817-fx7tw")

# 🔥 起飞前自检：检查是否有 Key
if not ARK_API_KEY:
    print("🚨 [严重错误] 未找到 ARK_API_KEY！")
    print("请检查您的 .env 文件中是否包含 ARK_API_KEY=xxx")

client = Ark(api_key=ARK_API_KEY)

# ==========================================
# 评分与提取标准 Prompt
# ==========================================
SCORING_PROMPT = """
你是一位专业的医学评估专家。你的任务是根据【访谈对话记录】，提取数据并完成《老年人营养不良风险评估表》。

【任务一：提取基本信息】
请从对话中提取以下生理指标（如未提及填 "未知"）：
- 姓名、年龄、性别
- 身高 (Height, m)
- 体重 (Weight, kg)
- BMI (如果对话没提，请根据身高体重计算：体重/身高^2，保留一位小数)

【任务二：按照表格打分】
请根据对话内容，对以下 15 个项目进行打分。
*注意：如果某项未提及，请设为 null 或根据上下文合理推断。

**第一部分：初筛 (Screening)**
1. **BMI** (0分: <19或>28; 1分: 19-21或26-28; 2分: 21-23或24-26; 3分: 23-24)
   *注：若无具体数值，用户自述"正常"记3分，"偏瘦"记0分。
2. **近3个月体重变化** (0分: 变动>3kg; 1分: 不知道; 2分: 变动1-3kg; 3分: 无变化)
3. **活动能力** (0分: 卧床; 1分: 依赖工具/轮椅; 2分: 独立户外活动)
4. **牙齿状况** (0分: 全口/半口缺; 1分: 用义齿; 2分: 正常)
5. **神经精神** (0分: 严重痴呆/抑郁; 1分: 轻度; 2分: 无)
6. **饮食量变化** (0分: 严重减少; 1分: 中度减少; 2分: 无变化)

**第二部分：评估 (Assessment)**
7. **慢性病>3种** (0分: 是; 1分: 否)
8. **服药>3种** (0分: 是; 1分: 否)
9. **是否独居** (0分: 是; 1分: 否)
10. **睡眠时间** (0分: <5h; 1分: ≥5h)
11. **户外活动时间** (0分: <1h; 1分: ≥1h)
12. **文化程度** (0分: 小学及以下; 1分: 中学及以上)
13. **经济状况** (0分: 差; 0.5分: 一般; 1分: 良好)
14. **进食能力** (0分: 依赖别人; 1分: 稍有困难; 2分: 自行进食)
15. **一天餐次** (0分: 1次; 1分: 2次; 2分: 3次及以上)

【输出 JSON 格式要求】
{
    "patient_info": {
        "name": "String",
        "age": "String",
        "gender": "String",
        "height_m": "String",
        "weight_kg": "String",
        "bmi_value": "String"
    },
    "scores": {
        "q1_bmi": Score,
        "q2_weight_loss": Score,
        "q3_mobility": Score,
        "q4_dental": Score,
        "q5_neuro": Score,
        "q6_intake": Score,
        "q7_chronic": Score,
        "q8_meds": Score,
        "q9_alone": Score,
        "q10_sleep": Score,
        "q11_outdoor": Score,
        "q12_education": Score,
        "q13_economy": Score,
        "q14_feeding": Score,
        "q15_meals": Score
    },
    "total_score": TotalInt,
    "summary": "医生建议总结"
}
"""


def save_to_excel(analysis_data, output_dir):
    """根据 Ark 分析结果，生成高保真 Excel 报告"""
    try:
        p_info = analysis_data.get("patient_info", {})
        scores = analysis_data.get("scores", {})
        total_score = analysis_data.get("total_score", 0)

        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        filename = f"评估报告_{p_info.get('name', '未命名')}_{timestamp}.xlsx"
        save_path = Path(output_dir) / filename

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "MNA-SF评估表"

        thin_border = Border(left=Side(style='thin'), right=Side(style='thin'),
                             top=Side(style='thin'), bottom=Side(style='thin'))
        align_center = Alignment(horizontal='center', vertical='center', wrap_text=True)
        align_left = Alignment(horizontal='left', vertical='center', wrap_text=True)
        font_bold = Font(name='宋体', bold=True, size=11)
        font_title = Font(name='黑体', bold=True, size=16)

        ws.column_dimensions['A'].width = 30
        for col in ['B', 'C', 'D', 'E']:
            ws.column_dimensions[col].width = 15

        # --- 1. 表头 ---
        ws.merge_cells('A1:E1')
        ws['A1'] = "老年人营养不良风险评估表 (MNA-SF)"
        ws['A1'].font = font_title
        ws['A1'].alignment = align_center

        ws['A2'] = f"姓名: {p_info.get('name', '')}"
        ws['B2'] = "年龄(岁)"
        ws['C2'] = p_info.get('age', '')
        ws['D2'] = "性别"
        ws['E2'] = p_info.get('gender', '')

        ws['A3'] = f"身高 (m): {p_info.get('height_m', '')}"
        ws['B3'] = f"体重 (kg): {p_info.get('weight_kg', '')}"
        ws.merge_cells('C3:E3')
        ws['C3'] = f"体质指数 (BMI): {p_info.get('bmi_value', '')}"

        for row in range(2, 4):
            for col in range(1, 6):
                cell = ws.cell(row=row, column=col)
                cell.border = thin_border
                cell.alignment = align_left

        # --- 2. 初筛 ---
        ws.merge_cells('A5:E5')
        ws['A5'] = "初筛 (Screening)"
        ws['A5'].font = font_bold
        ws['A5'].fill = PatternFill("solid", fgColor="E0E0E0")
        for cell in ws['A5:E5'][0]: cell.border = thin_border

        titles = ["项目", "0分", "1分", "2分", "3分"]
        for i, t in enumerate(titles):
            c = ws.cell(row=6, column=i + 1, value=t)
            c.border = thin_border
            c.alignment = align_center
            c.font = font_bold

        screen_items = [
            ("q1_bmi", "1. BMI", "BMI < 19", "19≤BMI<21", "21≤BMI<23", "BMI≥23"),
            ("q2_weight_loss", "2. 体重变化", "减少>3kg", "不知道", "1~3kg", "无变化"),
            ("q3_mobility", "3. 活动能力", "卧床", "需辅助", "能自理", "-"),
            ("q4_dental", "4. 牙齿状况", "缺齿/无义齿", "有义齿", "正常", "-"),
            ("q5_neuro", "5. 神经精神", "严重痴呆/抑郁", "轻度", "无", "-"),
            ("q6_intake", "6. 饮食变化", "严重减少", "中度减少", "无变化", "-")
        ]

        current_row = 7
        for key, title, t0, t1, t2, t3 in screen_items:
            ws.cell(row=current_row, column=1, value=title).border = thin_border
            ws.cell(row=current_row, column=2, value=t0).border = thin_border
            ws.cell(row=current_row, column=3, value=t1).border = thin_border
            ws.cell(row=current_row, column=4, value=t2).border = thin_border
            ws.cell(row=current_row, column=5, value=t3).border = thin_border

            score = scores.get(key)
            if score is not None:
                target_col = int(score) + 2
                if 2 <= target_col <= 5:
                    cell = ws.cell(row=current_row, column=target_col)
                    cell.fill = PatternFill("solid", fgColor="FFFF00")
                    cell.font = Font(name='宋体', bold=True, color="FF0000")
            current_row += 1

        # --- 3. 评估 ---
        ws.merge_cells(f'A{current_row}:E{current_row}')
        ws[f'A{current_row}'] = "评估 (Assessment)"
        ws[f'A{current_row}'].font = font_bold
        ws[f'A{current_row}'].fill = PatternFill("solid", fgColor="E0E0E0")
        for cell in ws[f'A{current_row}:E{current_row}'][0]: cell.border = thin_border
        current_row += 1

        assess_items = [
            ("q7_chronic", "7. 慢性病>3种", "是", "否", "-", "-"),
            ("q8_meds", "8. 服药>3种", "是", "否", "-", "-"),
            ("q9_alone", "9. 是否独居", "是", "否", "-", "-"),
            ("q10_sleep", "10. 睡眠时间", "<5h", "≥5h", "-", "-"),
            ("q11_outdoor", "11. 户外活动", "<1h", "≥1h", "-", "-"),
            ("q12_education", "12. 文化程度", "小学及以下", "中学及以上", "-", "-"),
            ("q13_economy", "13. 经济状况", "差", "一般(0.5)", "良好", "-"),
            ("q14_feeding", "14. 进食能力", "需人喂", "困难", "自理", "-"),
            ("q15_meals", "15. 一天餐次", "1餐", "2餐", "3餐", "-"),
        ]

        for key, title, t0, t1, t2, t3 in assess_items:
            ws.cell(row=current_row, column=1, value=title).border = thin_border
            ws.cell(row=current_row, column=2, value=t0).border = thin_border
            ws.cell(row=current_row, column=3, value=t1).border = thin_border
            ws.cell(row=current_row, column=4, value=t2).border = thin_border
            ws.cell(row=current_row, column=5, value=t3).border = thin_border

            score = scores.get(key)
            if score is not None:
                if key == "q13_economy":
                    if score == 0:
                        target_col = 2
                    elif score == 0.5:
                        target_col = 3
                    elif score == 1:
                        target_col = 4
                    else:
                        target_col = -1
                else:
                    target_col = int(score) + 2

                if 2 <= target_col <= 5:
                    cell = ws.cell(row=current_row, column=target_col)
                    cell.fill = PatternFill("solid", fgColor="FFFF00")
                    cell.font = Font(name='宋体', bold=True, color="FF0000")
            current_row += 1

        # --- 4. 总分 ---
        current_row += 1
        ws.merge_cells(f'A{current_row}:E{current_row}')
        result_str = "营养良好" if total_score >= 24 else ("有营养不良风险" if total_score >= 17 else "营养不良")
        ws[f'A{current_row}'] = f"总分: {total_score} 分  |  评估结果: {result_str}"
        ws[f'A{current_row}'].font = Font(name='黑体', bold=True, size=14, color="0000FF")
        ws[f'A{current_row}'].alignment = align_center
        for cell in ws[f'A{current_row}:E{current_row}'][0]: cell.border = thin_border

        wb.save(save_path)
        print(f"✅ [Excel] 报告已生成: {save_path}")
        return str(save_path)

    except Exception as e:
        print(f"❌ [Excel] 生成失败: {e}")
        return None


def generate_report(dialogue_log: list, output_dir: str):
    print("\n🔍 [专家分析] 正在分析访谈数据，填写15项详细表格...")

    transcript = ""
    for item in dialogue_log:
        role = "护士" if item['role'] == 'bot' else "老人"
        transcript += f"{role}: {item['content']}\n"

    try:
        completion = client.chat.completions.create(
            model=ARK_MODEL,
            messages=[
                {"role": "system", "content": SCORING_PROMPT},
                {"role": "user", "content": f"以下是访谈记录：\n{transcript}"}
            ],
            temperature=0.1,
        )

        result_text = completion.choices[0].message.content
        result_text = result_text.replace("```json", "").replace("```", "").strip()

        analysis_data = json.loads(result_text)

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        json_filename = f"assessment_report_{timestamp}.json"
        json_filepath = os.path.join(output_dir, json_filename)

        with open(json_filepath, "w", encoding="utf-8") as f:
            json.dump(analysis_data, f, ensure_ascii=False, indent=2)

        p_info = analysis_data.get('patient_info', {})
        print(f"📊 [JSON] 数据已保存: {json_filepath}")
        print(f"👤 [档案] {p_info.get('name')} | 身高:{p_info.get('height_m')} | 体重:{p_info.get('weight_kg')}")

        # 🔥🔥🔥 核心修改 1：捕获返回的 excel 路径 🔥🔥🔥
        excel_path = save_to_excel(analysis_data, output_dir)

        print(f"🌟 [总分] {analysis_data.get('total_score')} 分")

        # 🔥🔥🔥 核心修改 2：返回 (数据, 路径) 元组 🔥🔥🔥
        return analysis_data, excel_path

    except Exception as e:
        print(f"❌ [分析失败] {e}")
        # 失败时返回两个 None
        return None, None


def generate_report_manual(frontend_data, output_dir):
    """
    手动模式报告生成器：不需要 LLM，直接把前端填的答案填入 Excel
    frontend_data 结构示例:
    {
        "answers": {"1": 0, "2": 3, ...},
        "total_score": 18,
        "summary": "有风险..."
    }
    """
    print("\n📝 [手动模式] 正在生成 Excel 报告...")

    # 1. 建立题号到 Excel 字段的映射表
    # 必须和 save_to_excel 里的 key 对应
    id_map = {
        "1": "q1_bmi",
        "2": "q2_weight_loss",
        "3": "q3_mobility",
        "4": "q4_dental",
        "5": "q5_neuro",
        "6": "q6_intake",
        "7": "q7_chronic",
        "8": "q8_meds",
        "9": "q9_alone",
        "10": "q10_sleep",
        "11": "q11_outdoor",
        "12": "q12_education",
        "13": "q13_economy",
        "14": "q14_feeding",
        "15": "q15_meals"
    }

    # 2. 转换分数格式
    raw_answers = frontend_data.get("answers", {})
    formatted_scores = {}

    for qid, score in raw_answers.items():
        key = id_map.get(str(qid))  # 确保 qid 转为字符串查找
        if key:
            formatted_scores[key] = score

    # 3. 构造符合 save_to_excel 要求的数据结构
    analysis_data = {
        "patient_info": {
            "name": "自测用户",  # 选择模式暂时没有录入姓名，给个默认值
            "age": "-",
            "gender": "-",
            "height_m": "-",
            "weight_kg": "-"
        },
        "scores": formatted_scores,
        "total_score": frontend_data.get("total_score", 0),
        "summary": frontend_data.get("summary", "")
    }

    # 4. 复用核心逻辑生成 Excel
    excel_path = save_to_excel(analysis_data, output_dir)

    # 5. 返回 Excel 文件名 (供前端下载)
    if excel_path:
        return os.path.basename(excel_path)
    return None


# ==========================================
# 测试入口
# ==========================================
if __name__ == "__main__":
    if not os.path.exists("logs"):
        os.makedirs("logs")

    mock_dialogue = [
        {"role": "bot", "content": "您好，请先自我介绍一下？"},
        {"role": "user", "content": "我叫王富贵，今年82了，男的。"},
        # ... (这里省略，太长了)
    ]
    # 注意：这里的测试代码我们就不改了，因为重点是给 server.py 供货