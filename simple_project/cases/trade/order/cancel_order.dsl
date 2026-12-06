# 订单子模块：取消订单
用例.基本信息(
    用例id=["TC202"],
    用例名称="取消待支付订单",
    用例标签=["trade", "order"],
    用例作者="lxl",
).前后置(
    数据=订单核对数据,
).步骤(
    "取消订单",
    cancelled=取消订单(令牌=数据["token"], 订单号=数据["order"]["order_id"]),
    输出("取消结果：{cancelled}"),
    断言(cancelled["status"] == "CANCELLED", 成功提示="订单已取消", 失败提示="订单状态不是已取消"),
    断言(cancelled["amount"] == 数据["expected_amount"], 成功提示="订单金额正确", 失败提示="订单金额不正确"),
    断言(cancelled["order_id"] == 数据["order"]["order_id"], 成功提示="订单号一致", 失败提示="订单号不一致"),
)
