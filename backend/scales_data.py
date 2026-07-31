# scales_data.py

# 💡 这是一个标准的 JSON 结构，前端拿到后可以直接循环渲染出题目和选项
NUTRITION_SCALE = {
    "scale_title": "老年人营养不良风险评估表",
    "total_score_desc": "总分30分。初筛总分14分，<12分提示有风险；总评估≥24分表示营养状况良好，<17分表示有明确营养不良。",
    "questions": [
        # ================= 初筛部分 (1-6) =================
        {
            "id": 1,
            "section": "初筛",
            "text": "1. BMI (体质指数)",
            "options": [
                {"label": "A", "content": "BMI < 19 或 > 28", "score": 0},
                {"label": "B", "content": "19 ≤ BMI < 21 或 26 < BMI ≤ 28", "score": 1},
                {"label": "C", "content": "21 ≤ BMI < 23 或 24 < BMI ≤ 26", "score": 2},
                {"label": "D", "content": "23 ≤ BMI ≤ 24", "score": 3}
            ]
        },
        {
            "id": 2,
            "section": "初筛",
            "text": "2. 近3个月体重变化",
            "options": [
                {"label": "A", "content": "减少或增加 > 3Kg", "score": 0},
                {"label": "B", "content": "不知道", "score": 1},
                {"label": "C", "content": "变化在 1Kg 到 3Kg 之间", "score": 2},
                {"label": "D", "content": "变化 < 1Kg (基本无变化)", "score": 3}
            ]
        },
        {
            "id": 3,
            "section": "初筛",
            "text": "3. 活动能力",
            "options": [
                {"label": "A", "content": "卧床", "score": 0},
                {"label": "B", "content": "需要依赖工具活动", "score": 1},
                {"label": "C", "content": "独立户外活动", "score": 2}
            ]
        },
        {
            "id": 4,
            "section": "初筛",
            "text": "4. 牙齿状况",
            "options": [
                {"label": "A", "content": "全口或半口缺", "score": 0},
                {"label": "B", "content": "用义齿", "score": 1},
                {"label": "C", "content": "正常", "score": 2}
            ]
        },
        {
            "id": 5,
            "section": "初筛",
            "text": "5. 神经精神疾病",
            "options": [
                {"label": "A", "content": "严重认知障碍或抑郁", "score": 0},
                {"label": "B", "content": "轻度认知障碍或抑郁", "score": 1},
                {"label": "C", "content": "无认知障碍或抑郁", "score": 2}
            ]
        },
        {
            "id": 6,
            "section": "初筛",
            "text": "6. 近三个月有无饮食量变化",
            "options": [
                {"label": "A", "content": "严重增加或减少", "score": 0},
                {"label": "B", "content": "增加或减少", "score": 1},
                {"label": "C", "content": "无变化", "score": 2}
            ]
        },
        # ================= 评估部分 (7-15) =================
        {
            "id": 7,
            "section": "评估",
            "text": "7. 患慢性病数 > 3种",
            "options": [
                {"label": "A", "content": "是", "score": 0},
                {"label": "B", "content": "否", "score": 1}
            ]
        },
        {
            "id": 8,
            "section": "评估",
            "text": "8. 服药时间在一个月以上的药物种类 > 3种",
            "options": [
                {"label": "A", "content": "是", "score": 0},
                {"label": "B", "content": "否", "score": 1}
            ]
        },
        {
            "id": 9,
            "section": "评估",
            "text": "9. 是否独居",
            "options": [
                {"label": "A", "content": "是", "score": 0},
                {"label": "B", "content": "否", "score": 1}
            ]
        },
        {
            "id": 10,
            "section": "评估",
            "text": "10. 睡眠时间",
            "options": [
                {"label": "A", "content": "小于 5小时/天", "score": 0},
                {"label": "B", "content": "大于等于 5小时/天", "score": 1}
            ]
        },
        {
            "id": 11,
            "section": "评估",
            "text": "11. 户外独立活动时间",
            "options": [
                {"label": "A", "content": "小于 1小时/天", "score": 0},
                {"label": "B", "content": "大于等于 1小时/天", "score": 1}
            ]
        },
        {
            "id": 12,
            "section": "评估",
            "text": "12. 文化程度",
            "options": [
                {"label": "A", "content": "小学及以下", "score": 0},
                {"label": "B", "content": "中学及以上", "score": 1}
            ]
        },
        {
            "id": 13,
            "section": "评估",
            "text": "13. 自我感觉经济状况",
            "options": [
                {"label": "A", "content": "差", "score": 0},
                {"label": "B", "content": "一般", "score": 0.5},
                {"label": "C", "content": "良好", "score": 1}
            ]
        },
        {
            "id": 14,
            "section": "评估",
            "text": "14. 进食能力",
            "options": [
                {"label": "A", "content": "依靠别人", "score": 0},
                {"label": "B", "content": "自行进食稍有困难", "score": 1},
                {"label": "C", "content": "自行进食", "score": 2}
            ]
        },
        {
            "id": 15,
            "section": "评估",
            "text": "15. 一天餐次",
            "options": [
                {"label": "A", "content": "1次", "score": 0},
                {"label": "B", "content": "2次", "score": 1},
                {"label": "C", "content": "3次及以上", "score": 2}
            ]
        }
    ]
}