# flutter_test

一个面向测开与 TSE 的 DSL 自动化测试框架：用接近自然语言的 `.dsl` 文件编排用例，用普通 Python 函数沉淀关键字，用 pytest 执行，用 Allure 查看结果，再用桌面客户端完成用例选择、构建和报告交付。

> 项目名沿用仓库名 `flutter_test`，和 Flutter 跨端 UI 框架无关。

## 目录

- [适合什么场景](#适合什么场景)
- [核心概念](#核心概念)
- [快速开始](#快速开始)
- [桌面客户端](#桌面客户端)
- [项目结构](#项目结构)
- [编写 DSL 用例](#编写-dsl-用例)
- [编写关键字](#编写关键字)
- [编写前后置](#编写前后置)
- [测试计划与环境](#测试计划与环境)
- [运行与报告](#运行与报告)
- [示例项目](#示例项目)
- [开发约定](#开发约定)
- [常见问题](#常见问题)
- [更多文档](#更多文档)

## 适合什么场景

- 业务用例需要让不熟悉 pytest 的同学也能读懂、修改和执行；
- 希望把接口调用、页面操作、数据构造封装成可复用的关键字；
- 希望前后置跟着业务目录走，而不是散落在每个用例文件里；
- 需要按测试计划或勾选用例只跑一部分范围；
- 需要本地实时看构建日志，并把 Allure 报告交给团队查看。

当前版本聚焦**本地执行 + 本地桌面管理**，不包含服务端用例管理、远程任务下发和 AI 分析。

## 核心概念

| 概念 | 默认位置 | 说明 |
| --- | --- | --- |
| 用例 | `simple_project/cases/**/*.dsl` | 用 DSL 描述步骤、输出和断言，pytest 自动收集 |
| 关键字 | `simple_project/case_lib/**/*.py` | 普通 Python 函数，通过 `@frame_keyword` 暴露给 DSL |
| 前后置 | `simple_project/cases/**/conftest.py` | pytest fixture，按所在目录层级生效 |
| 环境 | `simple_project/config/*.json` | 测试床配置，客户端显示 `env_name` |
| 测试计划 | `simple_project/task/**/*.json` | 一组用例 id，客户端显示 `plan_name` |
| 报告 | `simple_project/report/<时间戳>/` | Allure 原始结果，可生成 HTML 报告 |
| 日志 | `simple_project/case_log/<时间戳>.log` | 框架统一日志，按次运行生成 |

整体架构与执行链路如下：

![架构与执行流程图](img/架构流程图.png)

*图 1：从桌面端 / CLI / CI 入口，到 FrameApplication、pytest + DSL 插件、解析编译和 runtime，最终产出 Allure 报告、日志与构建面板输出。*

`.dsl` 用例和普通 pytest 用例共享同一套收集、标记、日志和报告体系，`-m` 过滤和测试计划也都能直接复用。

## 快速开始

要求 Python 3.10，在仓库根目录执行：

```bash
python -m venv .venv
```

激活虚拟环境：

```bash
# Windows PowerShell
.venv\Scripts\Activate.ps1

# Windows CMD
.venv\Scripts\activate.bat

# macOS / Linux
source .venv/bin/activate
```

安装依赖并运行默认测试计划：

```bash
python -m pip install -r requirements.txt
python main.py
```

默认配置会读取 `simple_project/task/demo_task.json` 和 `simple_project/config/test_bed_01.json`，运行示例项目中的 7 条 DSL 用例。运行结束后可以在终端看到 pytest 结果，原始结果和日志分别位于：

```text
simple_project/report/<时间戳>/
simple_project/case_log/<时间戳>.log
```

生成 Allure HTML 报告需要本机安装 Allure CLI（Python 依赖中已经包含 `allure-pytest`）：

```bash
allure --version
```

如果没有安装，可以先只查看 pytest 结果和原始 Allure 文件；安装后执行：

```bash
allure generate simple_project/report/<时间戳> -o simple_project/report/<时间戳>/report --clean --single-file
allure open simple_project/report/<时间戳>/report
```

> 必须在仓库根目录执行 `python main.py`。如果进入 `simple_project` 再执行，会找不到根目录的 `main.py`。

## 桌面客户端

`flutter_test_client` 是一个独立的 PySide6 桌面客户端，用于浏览项目、管理资源、勾选用例、执行构建和查看报告。它有自己的依赖，不依赖根目录的 Web 服务。

```bash
cd flutter_test_client
python -m pip install -r requirements.txt
python main.py --project ../simple_project
```

启动后也可以不传 `--project`，在项目选择窗口中选择 `simple_project`。

![用例勾选与构建](./img/客户端-用例构建.png)

*图 2：在用例目录勾选多条用例后，顶部构建按钮会自动显示本次构建范围。*

主要能力：

- 左侧资源树按「关键字 / 用例 / 环境 / 测试计划 / 报告」组织项目，目录带展开/收起状态；
- 用例目录以表格展示，支持勾选本页用例、点选当前行和分页；
- 只有存在构建目标时才允许构建：勾选用例、当前用例或测试计划；
- 顶部环境下拉框读取 `config/**/*.json` 的 `env_name`，构建时把环境传给框架；
- 构建前自动设置 `FRAME_PROJECT_NAME`、`FRAME_PROJECT_ROOT`、`FRAME_TEST_BED`、`FRAME_CASE_IDS` 或 `FRAME_TASK`；
- 选中测试计划后直接构建该计划，不需要手动输入用例 id；
- 报告目录可对某次构建执行 `allure generate`，右侧展示结果摘要，并可将完整 Allure 报告打包下载，也可复制本地报告链接；
- 打开 `.dsl` 文件后可以「预览 pytest」（`Ctrl+Shift+P`），把编辑器里的内容转译成等价的 pytest 用例写法；
- 底部构建窗口显示命令行、工作目录、实时日志、退出码和 pytest 统计。

![项目总览](img/客户端-项目总览.png)

*图 3：项目总览按“用例 / 关键字 / 环境 / 测试计划 / 报告”汇总项目资产。*

![测试计划与构建](img/客户端-测试计划与构建.png)

*图 4：选中测试计划即可构建，底部构建窗口显示命令、实时日志和 pytest 统计。*

客户端的完整操作说明、快捷键和目录结构见 [flutter_test_client/README.md](flutter_test_client/README.md)。

## 项目结构

```text
flutter_test/
├── frame/                          # 框架本体
│   ├── core/
│   │   ├── dsl/
│   │   │   ├── parser.py           # .dsl -> CaseDef
│   │   │   ├── compiler.py         # CaseDef -> pytest 用例
│   │   │   ├── preview.py          # CaseDef -> 等价的 pytest 写法（客户端预览）
│   │   │   ├── naming.py           # 用例名 -> pytest 函数名
│   │   │   ├── runtime.py          # 前后置、步骤、输出、断言执行
│   │   │   ├── plugin.py           # pytest 收集 .dsl 文件的插件
│   │   │   ├── registry.py         # 关键字 / 夹具注册
│   │   │   ├── nodes.py            # DSL 中间表示
│   │   │   └── errors.py           # 带文件行号的 DSL 异常
│   │   ├── frame_application.py    # 启动、选择计划、运行 pytest、生成报告
│   │   ├── frame_config.py         # 配置加载与覆盖
│   │   ├── frame_log.py            # 框架 logger
│   │   └── frame_bean.py           # 简单服务容器
│   └── utils/
│       ├── common_utils.py         # frame_case、retry、AssertUtil
│       └── http_utils.py           # HTTP 请求工具
│
├── simple_project/                 # 可直接运行的示例项目
│   ├── cases/                      # DSL 用例 + 目录级 conftest.py
│   │   ├── user/
│   │   ├── trade/order/
│   │   └── trade/payment/
│   ├── case_lib/                   # 关键字库
│   │   ├── common/                 # 假后端、上下文、通用关键字
│   │   ├── user/
│   │   ├── product/
│   │   └── trade/
│   ├── config/                     # 测试床 JSON
│   ├── task/                       # 测试计划 JSON
│   ├── report/                     # Allure 结果（内容默认不入库）
│   └── case_log/                   # 运行日志（默认不入库）
│
├── flutter_test_client/            # PySide6 桌面客户端
├── img/                            # 截图与流程图
├── conftest.py                     # pytest 钩子 + DSL 插件注册
├── project_config.py               # 项目级默认配置
├── self_conf.json                  # 本地覆盖配置
├── pytest.ini
├── main.py                         # 框架入口
└── requirements.txt
```

`simple_project` 既是一个电商交易示例，也是新增项目的模板。新增项目时复制这套目录结构，并调整 `project_config.py` 中的 `PROJECT_NAME`、`TASK` 和 `TEST_BED` 即可。

## 编写 DSL 用例

一个 `.dsl` 文件可以包含一条或多条用例：

```text
# simple_project/cases/user/login.dsl
用例.基本信息(
    用例id=["TC101"],
    用例名称="用户登录成功",
    用例标签=["user", "login", "smoke"],
    用例作者="lxl",
).前后置(
    凭据=用户凭据,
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

![DSL 用例结构](img/DSL用例结构图.png)

*图 5：基本信息、前后置和步骤三段式结构；一个 `.dsl` 文件可以包含多条用例。*

### 在客户端预览 pytest

DSL 负责编排，真正被执行的是框架编译出来的 pytest 用例。想确认「这段 DSL 会变成什么样的 pytest 代码」时，在客户端打开 `.dsl` 文件，点右上角「预览 pytest」（或 `Ctrl+Shift+P`），弹窗会按解析出来的 `CaseDef` 渲染等价写法：`@frame_case` 装饰器、fixture 形参、`with allure.step(...)`，以及 `输出` → `logger.info`、`断言` → `assert`。

![预览 pytest 按钮](img/客户端-预览pytest按钮.png)

*图 6：打开 `.dsl` 文件后，用例编辑区右上角出现「预览 pytest」。*

![pytest 预览弹窗](img/客户端-pytest预览.png)

*图 7：弹窗展示当前编辑器内容（含未保存修改）转译出的 pytest 写法，可以一键复制。*

预览只用于对照阅读，不改变执行方式：真正跑用例时仍然由 `frame.core.dsl.runtime` 逐条执行 DSL 节点。

### 三个段落

| 段落 | 是否必填 | 作用 |
| --- | --- | --- |
| `.基本信息(...)` | 必填，放在最前面 | 用例 id、名称、标签、作者 |
| `.前后置(...)` | 可选 | 把夹具绑定为当前用例的变量 |
| `.步骤(...)` | 至少一个 | 编排关键字调用、输出和断言 |

基本信息字段支持中文和英文别名：

- `用例id` / `case_id`：字符串或字符串列表，必填；用例 id 会自动补进标签；
- `用例名称` / `case_name`：不填时默认使用第一个用例 id；
- `用例标签` / `case_tags`：标签列表，会同时成为 pytest marker 和 Allure 标签；
- `用例作者` / `case_author`：可选，写入 Allure。

段落名也支持 `base_info`、`fixture`、`fixure`、`step` 等英文写法；参数之间可以用逗号或换行分隔，`#` 开头的内容是注释，中文全角标点会自动转成半角（字符串内部保持原样）。

### 步骤里的变量和表达式

- `变量=关键字(...)`：调用关键字并把返回值保存到变量，后续步骤可以直接使用；
- `输出("...{变量}...")`：按当前上下文格式化并写入框架日志；
- `断言(表达式, 成功提示="...", 失败提示="...")`：表达式为真时通过，否则抛出断言失败；
- 步骤的第一个字符串是步骤描述，也可以显式写成 `描述="..."`；
- 关键字参数名使用 DSL 中的中文名，映射关系由关键字的 `params` 决定；
- DSL 只负责编排，不要在 DSL 里写复杂数据构造，放到关键字或夹具里。

### 等待与重试

关键字默认开启重试。需要等待时，在关键字调用中增加：

```text
order=查询订单(
    令牌=token,
    订单号=order_id,
    等待次数=3,
    等待间隔=1,
    等待条件=lambda result: result["status"] == "PAID",
)
```

| DSL 参数 | 对应重试参数 | 说明 |
| --- | --- | --- |
| `等待次数` | `r_retry_count` | 重试次数，默认 0，不重试 |
| `等待间隔` | `r_wait_time` | 每次重试间隔，单位秒 |
| `等待条件` | `r_expr` | 接收返回值的校验函数，不满足时触发重试 |

如果关键字声明的 `is_retry=False`，使用这些等待参数会直接报错，避免误以为在重试。

## 编写关键字

关键字仍然是普通 Python 函数，放在 `simple_project/case_lib` 下，用 `@frame_keyword` 注册：

```python
# simple_project/case_lib/user/keywords.py
from frame.core.dsl import frame_keyword
from frame.core.frame_log import get_logger

from ..common.context import get_context

logger = get_logger()


@frame_keyword(
    name='登录',
    params={'用户名': 'username', '密码': 'password'},
)
def login(username, password):
    token = get_context().backend.login(username, password)
    logger.info(f'用户登录成功：{username}')
    return token
```

规则：

- 默认递归导入 `<PROJECT_NAME>/case_lib` 下的所有 Python 模块，支持按业务嵌套子目录；
- `name` 是 DSL 中使用的名字；`params` 把 DSL 参数名映射到 Python 形参名；
- 没有在 `params` 中映射的参数按同名处理；
- 未传且没有默认值的参数会在调用前报错，不会把错误拖到业务代码里；
- `is_retry=True` 是默认值，关键字自动获得重试能力；
- 需要在关键字里同时记录前置信息时，统一使用框架 logger，不要使用 `print`；
- 关键字在某个 DSL 步骤里执行时，它写出的 logger 日志会自动归到该步骤的「步骤日志」里。

如果项目需要限制导入范围，可以在 `project_config.py` 或 `self_conf.json` 中设置 `DSL_LIB_MODULES`，显式列出要加载的模块。

## 编写前后置

前后置统一写成 pytest fixture，放在 `cases` 目录下按层级组织：

```python
# simple_project/cases/user/conftest.py
from frame.core.dsl import frame_fixure
from frame.core.frame_log import get_logger

logger = get_logger()


@frame_fixure(name='用户凭据')
def user_credentials(测试上下文):
    account = 测试上下文.backend.get_account('alice')
    logger.info(f"前置：准备用户凭据 {account['username']}")
    yield account
    logger.info('后置：清理用户凭据')
```

> 装饰器名是 `frame_fixure`（框架历史拼写，保持兼容），不是 `fixture`。

前后置里的日志会自动跟着它自己的步骤走：`yield` 之前的前置日志挂到「Set up」里该夹具的步骤上，`yield` 之后的后置日志挂到「Tear down」对应步骤，展开步骤即可查看。

夹具层级：

| 位置 | 作用范围 | 示例 |
| --- | --- | --- |
| `cases/conftest.py` | 所有用例 | 测试上下文，`auto_use=True` |
| `cases/<模块>/conftest.py` | 该模块及其子目录 | 用户凭据、交易用户、待支付订单 |
| `cases/<模块>/<子模块>/conftest.py` | 该子模块 | 订单核对数据、已支付订单 |

约定：

- `yield` 之前是前置，`yield` 出的对象会注入给 DSL 中通过 `变量=夹具名` 绑定的变量；`yield` 之后是后置，用例失败也会执行；
- `auto_use=True` 的夹具不需要在 DSL 的 `.前后置(...)` 中绑定，pytest 会自动执行；
- 夹具函数的参数名要和依赖的夹具名一致（支持中文），例如 `def paid_order(待支付订单)`；
- 根目录 `conftest.py` 只放 pytest 钩子和 DSL 插件注册，不放业务夹具；
- 新模块要使用独立夹具时，把 `conftest.py` 放到对应目录，不要把所有夹具堆在根目录。

## 测试计划与环境

### 测试计划

`task` 下的 JSON 描述一组要执行的用例：

```json
{
  "plan_name": "冒烟测试计划",
  "case_ids": ["TC101", "TC201", "TC301"]
}
```

- `case_ids`：框架实际使用的用例 id 列表；每个 id 都会被 `frame_case` 注册成 pytest marker；
- `plan_name`：桌面客户端展示用的名称，框架执行时不依赖它；
- 计划文件路径相对于 `task` 目录，不带 `.json` 后缀。例如 `TASK='trade/order_plan'` 对应 `task/trade/order_plan.json`。

一个用例文件里有多个用例时，只要 `case_ids` 中包含其中某个 id，就只会执行对应用例。

### 环境

`config` 下的每个 JSON 是一个测试床：

```json
{
  "env_name": "测试环境01",
  "remote_ip": "127.0.0.1",
  "user_list": [1, 2, 3, 4]
}
```

- `env_name`：桌面客户端展示用的名称，框架执行时不依赖它；
- 其余键由关键字或夹具按需读取，例如：

```python
from frame.core.frame_config import ConfigManager

host = ConfigManager.get('remote_ip')
```

- `TEST_BED='test_bed_01'` 对应 `config/test_bed_01.json`；测试床文件可以放在 `config` 的子目录中，用相对路径引用。

### 切换当前计划与环境

直接修改 `project_config.py`：

```python
CONFIG_DICT['TASK'] = 'smoke_plan'
CONFIG_DICT['TEST_BED'] = 'test_bed_02'
```

或者不改代码，用环境变量覆盖：

```powershell
# Windows PowerShell
$env:FRAME_TASK = 'trade/order_plan'
$env:FRAME_TEST_BED = 'test_bed_02'
python main.py
```

```bash
# macOS / Linux
FRAME_TASK=trade/order_plan FRAME_TEST_BED=test_bed_02 python main.py
```

### 配置覆盖

配置按以下层次生效：

1. `project_config.py` 中的 `CONFIG_DICT`：项目默认值；
2. `self_conf.json`：本地覆盖，适合放个人环境，不要提交敏感信息；
3. 客户端或 CI 设置的环境变量：覆盖项目、测试床、计划和本次用例范围。

`self_conf.json` 的格式：

```json
{
  "frame_conf": {
    "TASK": "smoke_plan",
    "AUTO_CREATE_ALLURE_REPORT": true
  },
  "user_conf": {
    "remote_ip": "10.0.0.12"
  }
}
```

`frame_conf` 覆盖框架配置，`user_conf` 覆盖当前测试床的键值。客户端会自动设置以下变量：

| 环境变量 | 含义 |
| --- | --- |
| `FRAME_PROJECT_NAME` | 项目目录名，例如 `simple_project` |
| `FRAME_PROJECT_ROOT` | 项目所在目录 |
| `FRAME_TEST_BED` | 环境文件相对 `config` 的路径，不带 `.json` |
| `FRAME_TASK` | 计划文件相对 `task` 的路径，不带 `.json` |
| `FRAME_CASE_IDS` | 逗号分隔的用例 id；设置后跳过计划文件，只运行这些用例 |

## 运行与报告

### 运行

```bash
python main.py
```

执行流程：

1. 加载 `project_config.py`、`self_conf.json` 和环境变量；
2. 如果设置了 `FRAME_CASE_IDS`，使用这些 id；否则读取 `TASK` 对应的计划文件；
3. pytest 收集 `.dsl` 和普通 pytest 用例，按用例 id / 标签过滤；
4. DSL runtime 依次执行前后置、步骤、关键字、输出和断言；
5. 结果写入本次运行的 Allure 目录，日志写入 `case_log`。

调试单条用例时，用 `FRAME_CASE_IDS` 限定本次范围，仍然通过框架入口执行：

```powershell
# Windows PowerShell
$env:FRAME_CASE_IDS = 'TC201'
python main.py
```

```bash
# macOS / Linux
FRAME_CASE_IDS=TC201 python main.py
```

这样 logger、配置、Allure 输出和报告目录都由 `FrameApplication` 正常初始化。不要绕过 `main.py` 直接执行 `pytest simple_project/cases`，根目录 `conftest.py` 依赖框架启动阶段完成的服务初始化。

### Allure 报告

每次运行会创建独立目录：

```text
simple_project/report/2026_01_01_12_00_00/
├── *-result.json
├── *-container.json
├── *-attachment.*
└── report/
    └── index.html          # 开启自动生成后出现
```

手动生成并打开：

```bash
allure generate simple_project/report/<时间戳> -o simple_project/report/<时间戳>/report --clean --single-file
allure open simple_project/report/<时间戳>/report
```

如果希望运行结束后自动生成，把 `AUTO_CREATE_ALLURE_REPORT` 设为 `True`：

```python
# project_config.py
CONFIG_DICT['AUTO_CREATE_ALLURE_REPORT'] = True
```

或在 `self_conf.json` 的 `frame_conf` 中覆盖。自动生成依赖 `allure` 命令在 `PATH` 中可用；没有安装 CLI 时，pytest 仍会正常执行，只是没有 HTML 报告。

报告默认使用 `--single-file` 生成，CSS、JS 和测试数据都内嵌在 `index.html`，可以直接在浏览器打开。

日志按「步骤」归档：每个步骤执行期间 `logger` 的输出会作为「步骤日志」附件挂在该步骤下，展开步骤就能看到；前后置（Set up / Tear down）的日志同理挂在自己的步骤上。用例级别不再额外挂一份整篇 `log`，避免和步骤日志重复。

![在步骤里查看 logger 输出](img/Allure-步骤日志.png)

*图 8：展开「使用正确的用户名和密码登录」，步骤下面就是这一步的 logger 输出。*

![前后置步骤的日志](img/Allure-前置日志.png)

*图 9：「Set up」里的「用户凭据」「测试上下文」也各带一个「步骤日志」附件，前置/后置日志不会混到用例级别。*

完整运行日志仍然写入 `simple_project/case_log/<时间戳>.log`；报告里只保留按步骤归档的部分，方便定位某一步做了什么。

![Allure 报告摘要](img/客户端-Allure报告.png)

*图 10：桌面端读取 Allure 原始结果，展示总数、通过/失败和用例明细；点击「下载报告」保存 Allure 报告压缩包，也可复制本地链接预览。*

![报告列表倒序](img/客户端-报告列表.png)

*图 11：报告目录按构建时间倒序展示，左侧资源树和右侧列表都让最新记录排在最上面。*

> 只有包含 `*-result.json` 的构建记录才能生成 Allure 报告。空构建或旧的 HTML 报告目录不会被当作原始结果，客户端会提示“没有可生成的 Allure 结果”，不再把 Allure 的 Java 异常直接弹给用户。

报告目录和日志目录默认被 `.gitignore` 忽略，只保留 `simple_project/report/.gitkeep`。

## 示例项目

`simple_project` 模拟一条电商交易链路，使用内存假后端，不依赖外部服务：

| 模块 | 用例 id | 场景 |
| --- | --- | --- |
| 用户 | `TC101` | 用户登录成功 |
| 用户 | `TC102` | 用户登录失败 |
| 用户 | `TC111` | 查询用户信息 |
| 订单 | `TC201` | 创建订单 |
| 订单 | `TC202` | 取消待支付订单 |
| 支付 | `TC301` | 支付待支付订单 |
| 支付 | `TC302` | 已支付订单退款 |

提供的测试计划：

| 计划文件 | 展示名 | 用例数 |
| --- | --- | --- |
| `task/demo_task.json` | 全量回归计划 | 7 |
| `task/smoke_plan.json` | 冒烟测试计划 | 3 |
| `task/trade/order_plan.json` | 交易链路计划 | 4 |

示例的业务数据构造、假后端和上下文在 `simple_project/case_lib/common`，用例编排在 `simple_project/cases`，可以直接作为新项目的起点。

## 开发约定

- Python 版本使用 3.10；
- 业务代码、关键字、夹具统一使用框架 logger，不写 `print`；框架 logger 在步骤和前后置里会自动归档到报告对应步骤；
- DSL 只做步骤编排，复杂数据准备放到关键字或夹具；
- 用例 id 必须唯一，标签会自动补上用例 id；
- 用例文件使用小写蛇形命名，例如 `create_order.dsl`；
- 模块说明放在同目录的 `README.md`；
- 项目截图和示意图统一放在根目录 `img/`；
- 框架目录 `frame/` 保持通用，项目特有的业务逻辑放在 `simple_project` 下。

## 常见问题

### 报 `ModuleNotFoundError: No module named 'frame'`

在仓库根目录执行命令，或把仓库根目录加入 `PYTHONPATH`。不要只进入 `simple_project` 后运行 `python main.py`。

### 运行后显示 `No tests ran`

检查：

- `TASK` 指向的计划文件是否存在，路径是否相对于 `task` 目录；
- `case_ids` 是否和 DSL 里的 `用例id` 完全一致；
- 用例标签中是否包含对应 id（DSL 解析器会自动补，但手写 `frame_case` 时需要自己填）；
- 是否设置了 `FRAME_CASE_IDS`，导致计划文件被跳过。

### 报 `未找到前后置`

夹具没有被当前目录看到。检查：

- 公共夹具是否放在 `cases/conftest.py`；
- 模块夹具是否放在 `cases/<模块>/conftest.py`；
- 子模块夹具是否放在更深的对应目录；
- DSL 中绑定的夹具名是否和 `@frame_fixure(name=...)` 一致。

### 报 `变量不存在`

通常是变量在赋值前就被使用，或者赋值时变量名拼写不一致。DSL 的变量按步骤顺序生效，前一步的 `变量=...` 才能被后一步引用。

### 提示找不到 `allure` 命令

框架的 Python 依赖只包含 `allure-pytest`，HTML 报告还需要安装 Allure CLI。安装后确认 `allure --version` 可执行；否则先把 `AUTO_CREATE_ALLURE_REPORT` 设为 `False`，只查看 pytest 结果和原始结果文件。

### 报告里为什么没有整篇 log

框架 logger 不再向 root 传播，pytest 的 caplog 就不会再抓一份整篇日志，报告里也就不会多出一个和「步骤日志」重复的 `log` 附件。每一步的日志看该步骤的「步骤日志」，要完整时间线就看 `simple_project/case_log/<时间戳>.log`。

### 桌面客户端无法启动

客户端依赖独立安装：

```bash
cd flutter_test_client
python -m pip install -r requirements.txt
python main.py --project ../simple_project
```

如果使用系统 Python 启动，确认 PySide6 已安装；更多说明见 [flutter_test_client/README.md](flutter_test_client/README.md)。

## 更多文档

- [示例项目说明](simple_project/README.md)
- [用例目录与夹具层级](simple_project/cases/README.md)
- [关键字库说明](simple_project/case_lib/README.md)
- [桌面客户端说明](flutter_test_client/README.md)
