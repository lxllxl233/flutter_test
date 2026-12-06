# flutter_test
README 图片解析异常可以查看 ： https://gitee.com/lxl-plus/flutter_test
## 框架简介
框架目标用户是测开和TSE

对于测开：
- 框架要足够简单，任何测开半小时内上手；
- 可切换测试床和选择不同的测试任务集，方便应对不同的需求；
- 可视化，降低调试成本；
- 可拓展，适应项目需要；
- 耦合性低，框架目录结构分明，对项目代码的改动不会影响框架功能；
- 提供多样的工具，避免过多重复造轮子；
- 用例管理；
- 自动化资产管理，例如关键字；
- 简化分析，使用ai提升分析效率【实验中】；

对于TSE：
- 可以选择用例构建，应对项目需要；
- 使用简单，不涉及自动化知识；
- 界面友好，可查看构建进度；

## 当前开发进度
- [x] 用例基本运行 
- [x] 测试任务编排
- [x] 测试床编排
- [x] 基本可视化【桌面客户端：语义化资源树、用例勾选构建、环境/测试计划/报告管理】
- [x] 测试报告，目前由allure生成，依赖allure
- [x] DSL 用例（`.dsl` 文本用例自动转成 pytest 用例运行）
- [ ] ai分析测试用例【实验中】
- [ ] 用例管理系统【包括测试用例、关键字、测试任务、测试床、构建下发、构建进度查看】

## 快速开始
项目开发使用 python 3.10。

框架本体依赖：

```bash
pip install -r requirements.txt
```

运行测试任务：

```bash
python main.py
```

### 桌面客户端

`flutter_test_client` 是独立的 PySide6 桌面端，用来浏览项目、勾选用例/测试计划、管理环境与关键字、生成 Allure 报告和构建调试。它自己管理依赖：

```bash
cd flutter_test_client
pip install -r requirements.txt
python main.py
```

启动后选择项目目录（例如 `simple_project`），即可在左侧语义化资源树中切换关键字、用例、环境、测试计划和报告；在用例列表勾选用例后构建选中用例，或点选用例/测试计划构建当前范围。客户端说明见 [flutter_test_client/README.md](flutter_test_client/README.md)。

![桌面客户端](./img/客户端预览.png)

## 常用功能
### 目录结构说明
总目录结构
![img.png](./img/项目目录结构.png)
框架目录
![img.png](./img/框架目录.png)
项目目录
![img.png](./img/测试项目目录.png)
### 用例编写
一个用例的基本结构如下，需要注意的是 case_tags 里要包含用例 case_id 里的用例id

框架通过FrameBean获取日志服务（自定义的服务也可以通过该类获取）。用例、关键字、前后置里统一用框架 logger 输出，不要用 print：

```python
from frame.core.frame_log import get_logger
logger = get_logger()
```

步骤与断言使用框架提供的组件
```python
from frame.core.frame_bean import FrameBean
from frame.core.frame_visualization import frame
from frame.utils.common_utils import frame_case, AssertUtil
logger = FrameBean.get_service('logger')
class TestFrame:
    @frame_case(
        case_id=["TC001"],
        case_name="用例 1",
        case_tags=["TC001", "标签1", "标签2"],
        case_author="long"
    )
    def test_logger_1(self):
        with frame.step('1步骤 1'):
            logger.info('日志1')
            AssertUtil.assert_equal(expr=(1 == 1 ), success_msg='验证成功', fail_msg='验证失败')
        with frame.step('1步骤 2'):
            logger.info('日志2')
```
### 前后置编写（fixture + yield）
用例的前后置统一写成 fixture，并且都放在 `cases` 目录下，按目录层级分成公共、模块、子模块三级（示例项目是电商交易场景：用户登录 → 加购物车 → 下单 → 支付 → 退款）：

```text
simple_project/
├── cases/
│   ├── conftest.py              # 公共前后置：cases 下所有用例可用
│   ├── user/
│   │   ├── conftest.py          # 用户模块前后置
│   │   └── login.dsl
│   └── trade/
│       ├── conftest.py          # 交易模块前后置
│       ├── order/
│       │   ├── conftest.py      # 订单子模块前后置
│       │   └── create_order.dsl
│       └── payment/
│           ├── conftest.py      # 支付子模块前后置
│           └── pay_order.dsl
└── case_lib/                    # 关键字库，按业务模块分目录
```

- 公共前后置：放在 `cases/conftest.py`，放多个模块共用的资源，例如测试上下文、登录客户端
- 模块前后置：放在 `cases/<模块>/conftest.py`，只服务该模块，例如用户凭据、交易用户、待支付订单
- 子模块前后置：放在更深一层的 `cases/<模块>/<子模块>/conftest.py`，只服务该子模块，例如订单核对数据、已支付订单
- 根目录 `conftest.py` 只放 pytest 钩子，不放夹具

`yield` 是前后置的分界线：yield 之前是前置，yield 出的对象由同名参数注入给用例或其它夹具，yield 之后是后置（用例失败也会执行）。

公共前后置示例（`cases/conftest.py`），`auto_use=True` 表示这条用例不用在 DSL 里绑定也会自动执行：

```python
# cases/conftest.py
from frame.core.dsl import frame_fixure
from frame.core.frame_log import get_logger
from simple_project.case_lib.common.context import reset_context

logger = get_logger()


@frame_fixure(name='测试上下文', auto_use=True)
def test_context():
    context = reset_context()
    logger.info('前置：初始化测试上下文（内存后端 + 种子数据）')
    yield context
    logger.info('后置：销毁测试上下文')
```

模块前后置示例（`cases/trade/conftest.py`），夹具之间可以像 pytest fixture 一样互相依赖：

```python
# cases/trade/conftest.py
from frame.core.dsl import frame_fixure
from frame.core.frame_log import get_logger
from simple_project.case_lib.common.context import get_context

logger = get_logger()


@frame_fixure(name='待支付订单')
def pending_order(交易用户, 购物车商品):
    backend = get_context().backend
    for item in 购物车商品:
        backend.add_to_cart(交易用户['token'], item['sku'], item['quantity'])
    order = backend.create_order(交易用户['token'], remark='模块夹具预置订单')
    logger.info(f"前置：预置待支付订单 {order['order_id']}")
    yield {**交易用户, 'order': order, 'products': 购物车商品}
    logger.info('后置：释放待支付订单')
```

`frame_fixure` 的参数：

| 参数 | 默认值 | 说明 |
| --- | --- | --- |
| `name` | 函数名 | DSL / pytest 里使用的夹具名，支持中文 |
| `scope` | `function` | pytest fixture 作用域 |
| `auto_use` | `False` | 为 `True` 时自动生效，用例不用在 `前后置` 里绑定 |

> 目录层级就是可见范围：`trade/order` 下的用例能用 `cases/conftest.py`、`cases/trade/conftest.py`、`cases/trade/order/conftest.py` 的夹具，但用不到 `user/` 或 `payment/` 下的夹具。

`scope` 对照表：

| 原来的写法 | 现在的写法 |
| --- | --- |
| `setup_method` / `teardown_method` | 普通 fixture（`scope="function"`，默认值） |
| `setup_class` / `teardown_class` | `scope="class"` 的 fixture |
| `setup_module` / `teardown_module` | `scope="module"` 的 fixture |
| `setup_function` / `teardown_function` | 模块级普通 fixture（默认 function 作用域） |
| 用标记位（如 `already_do`）实现"只初始化一次" | 直接给 fixture 设置对应 `scope`，无需标记位 |

> pytest 原生不支持 unittest 的 `setUp` / `tearDown`，需要前后置时一律改用 fixture + yield。

### DSL 用例编写
除了 Python 用例，也可以用 DSL 文本写用例。把 `.dsl` 文件放在 `cases` 目录下，pytest 会自动把它转换成 pytest 用例执行，`-m` 过滤、allure 报告、框架日志和钩子都和普通用例一致。

```text
# 文件：simple_project/cases/user/login.dsl
用例.基本信息(
    用例id=["TC101"],
    用例名称="用户登录成功",
    用例标签=["user", "login", "smoke"],
    用例作者="lxl",
).前后置(
    凭据=用户凭据,              # 来自 cases/user/conftest.py
).步骤(
    "使用正确的用户名和密码登录",
    token=登录(用户名=凭据["username"], 密码=凭据["password"]),
    输出("登录成功，令牌：{token}"),
    断言(token.startswith("token-"), 成功提示="返回了登录令牌", 失败提示="未返回登录令牌"),
).步骤(
    "查询当前登录用户信息",
    user=查询用户信息(令牌=token),
    输出("用户信息：{user}"),
    断言(user["nickname"] == "爱丽丝", 成功提示="昵称正确", 失败提示="昵称不匹配"),
)
```

写法说明：

- `用例id` 必填；`用例标签` 会自动补上所有用例id，方便任务文件按 id 过滤；
- `前后置` 把夹具绑定到 DSL 变量，步骤里用 `{变量}` 或表达式引用；`auto_use=True` 的夹具不用绑定；
- `步骤` 的第一个字符串是步骤描述，之后 `名称=表达式` 是赋值，裸表达式一般是关键字调用、`输出`、`断言`；
- 表达式就是 Python 表达式，可以用前面步骤的变量、夹具返回值，也支持下标、方法调用和 lambda；
- 参数之间逗号、换行都行，中文全角标点会自动转半角，支持 `#` 注释。

前后置按目录层级放置，放的位置决定作用范围：

```text
simple_project/cases/
├── conftest.py              # 公共前后置：所有 DSL 用例可用（测试上下文）
├── user/
│   ├── conftest.py          # 用户模块：用户凭据、已登录用户
│   └── login.dsl
└── trade/
    ├── conftest.py          # 交易模块：交易用户、购物车商品、待支付订单
    ├── order/
    │   ├── conftest.py      # 订单子模块：订单核对数据
    │   └── create_order.dsl
    └── payment/
        ├── conftest.py      # 支付子模块：已支付订单
        └── pay_order.dsl
```

- 公共前后置：写在 `cases/conftest.py`；
- 模块/子模块前后置：写在对应目录的 `conftest.py`，其它目录引用不到，天然隔离；
- 三者都用 `@frame_fixure` 声明，它同时是 pytest fixture，yield 之前是前置、yield 之后是后置；
- 夹具可以调用 `case_lib` 里的普通 Python 模块来造数据，示例里订单夹具会组合交易用户、购物车商品并预置订单。

```python
# cases/user/conftest.py：用户模块前后置
from frame.core.dsl import frame_fixure
from frame.core.frame_log import get_logger
from simple_project.case_lib.common.context import get_context

logger = get_logger()


@frame_fixure(name='用户凭据')
def user_credentials(测试上下文):
    account = 测试上下文.backend.get_account('alice')
    logger.info(f"前置：准备用户凭据 {account['username']}")
    yield account
    logger.info('后置：清理用户凭据')


@frame_fixure(name='已登录用户')
def logged_in_user(用户凭据):
    backend = get_context().backend
    token = backend.login(用户凭据['username'], 用户凭据['password'])
    yield {'token': token, 'user': backend.get_user(token)}
```

关键字放在 `case_lib` 目录下，按业务模块继续嵌套子目录；该目录下的模块会被递归导入完成注册，代码仍然是普通 Python 函数，用 `@frame_keyword` 映射名称与参数：

```python
# simple_project/case_lib/user/keywords.py
from frame.core.dsl import frame_keyword
from frame.core.frame_log import get_logger

from ..common.context import get_context

logger = get_logger()


@frame_keyword(name='登录', params={'用户名': 'username', '密码': 'password'})
def login(username, password):
    token = get_context().backend.login(username, password)
    logger.info(f'用户登录成功：{username}')
    return token
```

`case_lib` 的目录层级可以按业务继续拆分，例如：

```text
simple_project/case_lib/
├── common/                  # 通用关键字、种子数据、假后端、测试上下文
│   ├── backend.py
│   ├── context.py
│   ├── data.py
│   └── keywords.py
├── user/keywords.py         # 登录、查询用户信息
├── product/keywords.py      # 查询商品、加购物车
└── trade/
    ├── order/keywords.py    # 创建、取消、查询订单
    └── payment/keywords.py  # 支付、退款
```

参数规则：

- `params` 把 DSL 参数名映射到 Python 形参名，没在映射里的参数按同名处理；
- DSL 没传的参数按原函数默认值处理，例如 `创建订单(令牌=token)` 不传 `备注` 时使用 `''`；
- 原函数没有默认值的参数如果 DSL 没传，会在调用前直接报错，例如 `登录(用户名="alice")` 报 `missing a required argument: 'password'`；
- 关键字默认 `is_retry=True`，自动套框架的 `retry` 装饰器。

重试关键字可以在 DSL 里用中文参数触发重试，它们会映射到框架 `retry` 装饰器的参数：

| DSL 参数 | retry 参数 | 说明 |
| --- | --- | --- |
| `等待次数` | `r_retry_count` | 重试次数 |
| `等待间隔` | `r_wait_time` | 每次重试的等待秒数 |
| `等待条件` | `r_expr` | 返回值满足该表达式才算成功 |

DSL 核心代码在 `frame/core/dsl` 下：`parser.py` 解析 DSL，`registry.py` 提供 `frame_keyword` / `frame_fixure`，`runtime.py` 执行用例，`compiler.py` 把用例包装成 pytest 用例，`plugin.py` 负责收集 `.dsl` 文件。

想运行 DSL 用例，在任务文件的 `case_ids` 里加上对应用例 id 即可，或者直接用 `-m` 过滤。
### 测试床添加
可以在项目目录下面建测试床，json文件可以随需要填写
![img.png](./img/测试床.png)
测试床添加后可以配置当前项目使用该测试床
![img.png](./img/测试床引用.png)
可以在测试用例或者项目中使用下面的代码随时获取测试床配置的值，例如，获取刚刚配置的remote_ip的值
```python
from frame.core.frame_config import ConfigManager
remote_ip = ConfigManager.get('remote_ip')
```
### 测试任务管理
在项目目录下的task目录新建任务文件，这里的id对应用例标签（`用例标签`）里填写的用例id
![img.png](./img/task任务文件.png)
配置当前项目运行该任务
![img.png](./img/run该任务.png)
配置完成后执行main.py即可运行指定任务
### 动态自定义配置
在main.py同级下创建self_conf.json即可动态修改配置

frame_conf 里面填框架配置的键值对

user_conf 里面填测试床的键值对

填写后会这里的配置会在运行时覆盖原有的框架以及测试床配置
```json
{
  "user_conf": {},
  "frame_conf": {}
}
```
### allure报告生成（暂用allure生成报告）
生成报告需要你的机器安装allure,
运行框架时会打印报告的位置
![img.png](./img/报告位置.png)
运行后可以到该位置查看报告，默认只生成allure文件，需要自己执行命令生成报告（考虑默认是调试的情况）
![img.png](./img/allure文件.png)
执行以下命令生成报告
```bash
allure generate simple_project\report\2025_03_01_21_10_50 -o simple_project\report\2025_03_01_21_10_50\report --clean
```
可以看到标签作者和执行信息
![img.png](./img/report.png)
可以修改这个值在运行完成后自动生成报告
![img.png](./img/config报告生成.png)
配置后再运行即可自动生成报告
![img.png](./img/自动生成报告.png)