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
- [x] 基本可视化【简单的运行后通过查看】
- [x] 测试报告，目前由allure生成，依赖allure
- [x] DSL 用例（`.dsl` 文本用例自动转成 pytest 用例运行）
- [ ] ai分析测试用例【实验中】
- [ ] 用例管理系统【包括测试用例、关键字、测试任务、测试床、构建下发、构建进度查看】

## 快速开始
项目开发使用python版本是3.10

安装python后，执行

```bash
pip install -r requirements.txt
```
执行case_server下面的case_server.py运行服务器，打开网页 http://127.0.0.1:8080/index.html
```bash
python ./case_server/case_server.py
```
然后运行根目录下的main.py
```bash
python main.py
```
运行后即可查看到demo的运行结果
![img.png](./img/运行结果.png)
点击用例名称可以缩起列表
![img.png](./img/缩起用例运行结果.png)
点击请求路径可以查看请求的详情，包括请求头、参数、响应
![img.png](./img/请求路径.png)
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
用例的前后置统一写成 fixture，并且都放在 cases 目录下，按作用范围分成两级：

```text
simple_project/
└── cases/
    ├── conftest.py              # 全局夹具：cases 下所有用例可用
    └── demos/
        ├── conftest.py          # 特性夹具：只对 demos 这个特性生效
        └── test_frame.py
```

- 全局夹具：放在 `cases/conftest.py`，放多个特性共用的资源，例如 HTTP 客户端
- 特性夹具：放在 `cases/<特性目录>/conftest.py`，只服务该特性的前置/后置，例如该特性的测试床配置、临时目录、登录账号
- 根目录 `conftest.py` 只放 pytest 钩子，不放夹具

`yield` 是前后置的分界线：yield 之前是前置，yield 出的对象由同名参数注入给用例，yield 之后是后置（用例失败也会执行）。

全局夹具示例（`cases/conftest.py`）：

```python
import pytest
from frame.core.frame_log import get_logger
from frame.utils.http_utils import HttpClient

logger = get_logger()


@pytest.fixture(scope='class')
def frame_request():
    logger.info('前置：创建 HttpClient')
    client = HttpClient(base_url='https://tags.growingio.com')
    yield client
    logger.info('后置：关闭 HttpClient 会话')
    client.session.close()
```

特性夹具示例（`cases/demos/conftest.py`）：

```python
import pytest
from frame.core.frame_config import ConfigManager
from frame.core.frame_log import get_logger

logger = get_logger()


@pytest.fixture(scope='module')
def demo_testbed():
    logger.info('前置：读取 demos 特性测试床配置')
    yield {'remote_ip': ConfigManager.get('remote_ip')}
    logger.info('后置：清理 demos 特性环境')
```

用例通过参数名使用夹具，需要哪个就传哪个：

```python
class TestFrame:
    @frame_case(case_id=["TC001"], case_name="用例 1", case_tags=["TC001"], case_author="long")
    def test_logger_1(self, frame_request, demo_testbed):
        frame_request.get('/products/xxx')
        logger.info(demo_testbed['remote_ip'])
```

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
# 文件：simple_project/cases/demos/demo_case.dsl
用例.基本信息(
    用例id=["TC101"],
    用例名称="DSL 用例 1",
    用例标签=["TC101", "DSL"],
    用例作者="lxl",
).前后置(
    fixure_0=公共前后置示例,   # 来自 cases/conftest.py
    fixure_1=前后置示例1,      # 来自 cases/demos/conftest.py
    fixure_2=前后置示例2,
).步骤(
    "步骤1的描述",
    x=1,
    y=2,
    a=关键字1(参数1=x, 参数2=y),
    输出("输出内容: {a}"),
    断言(a == x, 成功提示="成功提示", 失败提示="失败提示"),
).步骤(
    "步骤2的描述",
    a=关键字2(参数1=x, 参数2=y, 等待次数=3, 等待间隔=3, 等待条件=lambda res: res == x),
    输出("输出内容: {a}"),
    断言(a == x, 成功提示="成功提示", 失败提示="失败提示"),
).步骤(
    输出("公共前后置返回的是: {fixure_0}"),
    输出("fixure_1夹具返回的是: {fixure_1}"),
)
```

写法说明：

- `用例id` 必填；`用例标签` 会自动补上所有用例id，方便任务文件按 id 过滤；
- `前后置` 把夹具绑定到 DSL 变量，步骤里用 `{变量}` 或表达式引用；
- `步骤` 的第一个字符串是步骤描述，之后 `名称=表达式` 是赋值，裸表达式一般是关键字调用、`输出`、`断言`；
- 表达式就是 Python 表达式，可以用前面步骤的变量、夹具返回值，也支持 lambda；
- 参数之间逗号、换行都行，中文全角标点会自动转半角，支持 `#` 注释。

前后置只有两种类型，放的位置决定作用范围：

```text
simple_project/cases/
├── conftest.py              # 公共前后置：所有 DSL 用例可用
└── demos/
    ├── conftest.py          # 特性前后置：只有 demos 目录下的 DSL 用例可用
    ├── data/                # 造数据可以继续嵌套模块（users.py / orders.py）
    └── demo_case.dsl
```

- 公共前后置：写在 `cases/conftest.py`；
- 特性前后置：写在 `cases/<特性目录>/conftest.py`，其它特性目录引用不到，天然隔离；
- 两者都用 `@frame_fixure` 声明，它同时是 pytest fixture，yield 之前是前置、yield 之后是后置；
- 夹具可以调用 `cases` 下更深层的模块来造数据，示例里 `data/users.py`、`data/orders.py` 组合出用户和订单数据。

```python
# cases/conftest.py：公共前后置
from frame.core.dsl import frame_fixure
from frame.core.frame_log import get_logger

logger = get_logger()


@frame_fixure(name='公共前后置示例')
def common_fixture():
    logger.info('前置：公共前后置示例')
    yield '公共数据'
    logger.info('后置：公共前后置示例')
```

```python
# cases/demos/conftest.py：特性前后置
from frame.core.dsl import frame_fixure
from simple_project.cases.demos.data.users import build_user


@frame_fixure(name='前后置示例1')
def feature_fixture_1():
    yield '示例1的返回值'


@frame_fixure(name='前后置示例2')
def feature_fixture_2():
    yield build_user('tester')
```

关键字放在 `case_lib` 目录下（该目录下的模块会被自动导入完成注册），代码仍然是普通 Python 函数，用 `@frame_keyword` 映射名称与参数：

```python
# simple_project/case_lib/dsl_demo.py
from frame.core.dsl import frame_keyword


@frame_keyword(name='关键字1', params={'参数1': 'param1', '参数2': 'param2'})
def keyword_1(param1=None, param2=None):
    return param1


@frame_keyword(name='必填关键字', params={'必填值': 'required_value'})
def keyword_required(required_value):
    return required_value
```

参数规则：

- `params` 把 DSL 参数名映射到 Python 形参名，没在映射里的参数按同名处理；
- DSL 没传的参数按原函数默认值处理，例如 `关键字1(参数1=5)` 里 `参数2` 用默认值 `None`；
- 原函数没有默认值的参数如果 DSL 没传，会在调用前直接报错，例如 `关键字「必填关键字」参数不合法：missing a required argument: 'required_value'`；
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
在项目目录下的task目录新建任务文件，这里的id对应case_tags里填写的用例id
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