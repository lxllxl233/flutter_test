# Flutter Test Studio（桌面端）

`flutter_test_client` 是独立的 PySide6 桌面客户端，用来浏览项目、管理用例/关键字/环境/测试计划、生成 Allure 报告并执行构建。它自己管理依赖，不依赖根目录的 Web 服务。

## 运行

```bash
cd flutter_test_client
pip install -r requirements.txt
python main.py
```

启动后会先选择项目目录，例如仓库根目录下的 `simple_project`。也可以用参数直接打开：

```bash
python main.py --project ../simple_project
```

Python 3.10+，界面使用 PySide6（Qt 6），Material 3 浅色风格。

![客户端预览](../img/客户端预览.png)

## 界面

- **顶部栏**：设置、环境切换、构建按钮。环境下拉框读取 `<项目>/config/**/*.json`，显示 `env_name`；构建时把选中的环境文件相对路径作为 `FRAME_TEST_BED` 传给框架。
- **左侧资源树**：
  - `case_lib` 显示为「关键字」、`cases` 显示为「用例」、`config` 显示为「环境」、`task` 显示为「测试计划」、`report` 显示为「报告」。
  - 文件夹带展开/收起箭头，选中项高亮。
  - 只通过右键目录新建内容，不再提供顶部「+ 文件 / + 目录」按钮。
  - 不同类型目录的右键菜单：
    - 关键字：只能新建 Markdown 文档。
    - 用例：新建 DSL 用例、Markdown 文档、目录。
    - 环境：新增环境、目录。
    - 测试计划：新增测试计划、目录。
    - 报告：对构建记录创建 Allure 报告。
- **用例列表**：
  - 目录下展示后台管理风格表格，左侧有复选框。
  - 勾选后顶部按钮变为「构建选中用例(n条)」；点选某一行（不勾选）时变为「构建当前用例」。
  - 双击表格行打开对应 DSL 文件，单击行用于选择构建目标。
  - 分页浏览，支持全选本页和清空勾选。
- **关键字**：目录页只展示关键字索引；双击来源文件可检视 Python 实现。
- **环境**：目录页展示环境列表，统一显示 `env_name`；双击环境文件检视 JSON，同时同步顶部环境下拉框。
- **测试计划**：目录页展示测试计划，名称读取 JSON 中的 `plan_name`；点选计划后顶部按钮变为「构建测试计划」。新增计划时通过「选择用例…」弹窗选择：左侧只展示用例目录，右侧展示目录下用例并勾选。
- **用例编辑**：打开 `.dsl` 时标题栏出现「预览 pytest」（`Ctrl+Shift+P`），弹窗展示当前编辑器内容（含未保存修改）转译出的等价 pytest 写法，支持一键复制；转译复用框架的解析器，不要求先保存文件。
- **报告**：映射 `report` 目录，按构建时间倒序展示；右键构建记录可执行 `allure generate`。生成后右侧展示 Allure 结果摘要，包含总数/通过/失败和每条用例耗时、标签；点击「下载报告」可保存 Allure 报告 ZIP 压缩包；点击「复制报告链接」会启动本地服务并把地址复制到剪贴板，展开步骤后附带该步骤的 logger 日志（前后置步骤同样附带）。只有包含 `*-result.json` 原始结果的记录才能生成报告，空构建或旧 HTML 目录会显示原因并隐藏生成入口。
- **底部构建窗口**：显示命令行、工作目录、实时日志、退出码和 pytest 统计；支持停止、清空、收起。

## 快捷键

| 快捷键 | 作用 |
| --- | --- |
| `Ctrl+O` | 打开项目 / 设置 |
| `Ctrl+S` | 保存当前文件 |
| `Ctrl+Shift+P` | 预览 pytest（当前 `.dsl` 文件） |
| `Ctrl+Space` | DSL 补全 |
| `F5` | 刷新文件树 |
| `F1` | DSL 语法提示 |

## 目录

```text
flutter_test_client/
├── main.py                 # 入口
├── requirements.txt        # 客户端依赖（PySide6）
├── assets/                 # 树展开、勾选等 SVG 图标
└── app/
    ├── theme.py            # Material 3 QSS
    ├── main_window.py      # 主窗口、导航、构建上下文
    ├── services/
    │   ├── project.py      # 环境、用例、关键字、测试计划、报告索引
    │   ├── builder.py      # QProcess 构建运行器
    │   ├── reports.py      # Allure 报告生成器
    │   └── pytest_preview.py  # DSL -> pytest 预览（复用框架解析器）
    └── widgets/
        ├── top_bar.py
        ├── project_tree.py
        ├── admin_views.py  # 用例/关键字/环境/计划/报告列表与报告页
        ├── file_view.py
        ├── code_editor.py  # 带行号/高亮的代码编辑器
        ├── build_panel.py
        ├── dialogs.py
        └── syntax.py
```

## 构建入口约定

按下「构建」前，必须先选择具体用例、勾选用例或选择测试计划；没有构建目标时按钮不可用。

客户端按以下顺序寻找入口：

1. `<项目>/main.py`
2. `<项目>/../main.py`（框架式布局，例如选择 `simple_project` 时使用仓库根目录的 `main.py`）
3. `<项目>/cases` 存在且没有筛选目标时，退化为 `python -m pytest <项目>/cases -q`

框架式布局下会设置：

- `FRAME_PROJECT_NAME=<项目目录名>`
- `FRAME_PROJECT_ROOT=<项目上级目录>`
- `FRAME_TEST_BED=<环境文件相对路径，不含 .json>`
- 构建选中/当前用例：`FRAME_CASE_IDS=TC201,TC202`
- 构建测试计划：`FRAME_TASK=<计划文件相对 task 目录的路径，不含 .json>`

框架的 `ConfigManager` / `FrameApplication` 会读取这些环境变量，因此顶部环境、勾选用例和测试计划都会真实影响本次构建。

构建优先使用项目自己的虚拟环境（`<项目>/.venv` 或 `<项目>/../.venv` 下的 Python），这样客户端环境只需要 PySide6，不必再装一遍框架依赖；找不到项目虚拟环境时才回退到客户端解释器。「预览 pytest」也遵循同样的原则：它只导入框架的解析/渲染模块（不加载 pytest、allure），因此客户端环境依旧只需要 PySide6。

## 说明

- 客户端会记住最近项目、窗口大小和分隔条位置；切换项目前会提示保存未保存的文件。
- 目前只做源码运行，不做打包编译。
- Allure 生成依赖系统已安装 `allure` 命令；右侧展示结果摘要，完整交互报告通过「下载报告」保存为 ZIP，或通过「复制报告链接」用本地服务预览。
- 新建 `.dsl` 会自动生成一条可运行的用例模板；新建 `.md` 会自动生成模块说明模板。
