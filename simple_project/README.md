# 电商交易示例项目

这是一个用于演示 DSL 用例框架的示例项目，模拟「用户登录 → 加购物车 → 下单 → 支付 → 退款」的完整交易链路。

## 目录

```text
simple_project/
├── case_lib/     # 关键字（客户端显示为「关键字」）
├── cases/        # DSL 用例与前后置夹具（客户端显示为「用例」）
├── config/       # 测试环境（客户端显示为「环境」，名称读取 env_name）
├── task/         # 测试计划（客户端显示为「测试计划」，名称读取 plan_name）
└── report/       # 构建报告（客户端显示为「报告」）
```

## 运行

在仓库根目录执行：

```bash
python main.py
```

默认测试计划为 `demo_task`，包含 7 条用例；另外提供：

- `task/smoke_plan.json`：冒烟测试计划
- `task/trade/order_plan.json`：交易链路计划

桌面客户端选择这些计划后，可以直接触发对应范围的构建。

## 约定

- `case_lib` 中放业务关键字，客户端只展示关键字索引，不展示模块说明；目录右键只允许新增 Markdown 文档。
- `cases` 中放 DSL 用例与夹具，客户端以用例列表形式展示，不展示模块说明；目录右键可以新增 DSL、Markdown 或子目录。
- `config` 下每个 JSON 用 `env_name` 作为展示名。
- `task` 下每个 JSON 使用 `plan_name` 作为展示名，并保留 `case_ids` 供框架执行。
- `report` 存放 pytest/Allure 原始结果，客户端可对某次记录生成并渲染 Allure 报告。
- 所有日志统一走框架 logger。
