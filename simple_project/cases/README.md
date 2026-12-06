# 用例目录

`cases` 存放 DSL 用例和前后置夹具。夹具按目录层级生效，越靠下越贴近具体业务。

## 夹具层级

| 位置 | 作用范围 | 示例 |
| --- | --- | --- |
| `cases/conftest.py` | 所有用例 | 测试上下文（`auto_use=True`） |
| `cases/user/conftest.py` | 用户模块 | 用户凭据、已登录用户 |
| `cases/trade/conftest.py` | 交易模块 | 交易用户、购物车商品、待支付订单 |
| `cases/trade/order/conftest.py` | 订单子模块 | 订单核对数据 |
| `cases/trade/payment/conftest.py` | 支付子模块 | 已支付订单 |

## 编写约定

- 文件名使用小写蛇形：`create_order.dsl`；
- 一条用例的 id 必须唯一，标签会自动补上 id；
- 模块说明写在同目录的 `README.md`，方便在文件树中直接检视；
- 用例只编排关键字和断言，数据构造放到 `case_lib` 或模块夹具里。

```text
cases/
├── conftest.py
├── user/
├── trade/
│   ├── order/
│   └── payment/
└── README.md
```
