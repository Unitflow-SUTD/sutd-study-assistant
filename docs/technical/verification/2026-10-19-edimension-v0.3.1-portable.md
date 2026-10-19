# 0.3.1 Windows 便携版验收

日期：2026-10-19（新加坡）。用户确认“下载、解压、双击、本人登录、选课下载”的免配置目标，并接受 onedir 便携目录和后续多个功能共用运行环境。0.3.0 源码启动包保留为历史；本记录只描述本轮实际便携产物及其边界。

## 交付与实现

- `Unitflow-course-sync-0.3.1-windows-portable.zip` 解压后只有一个日常程序入口 `Unitflow.exe`，配套运行材料放在 `_internal`，附用户说明、测试指南、更新记录及第三方许可。
- 自带 CPython 3.12.14、Playwright 1.64.0、其 Node 驱动和固定运行依赖。用户不需要安装 Python/Node、运行准备脚本或执行首次 pip 安装；沿用系统已安装的 Edge。
- 业务模块和 SDK 接口继续保持独立。新增薄入口处理冻结目录、结果留屏、Edge 缺失提示和明确诊断；没有改变学校认证或业务下载逻辑。
- 冻结模式优先以 EXE 所在目录作为默认资料/私有根，不依赖 cwd、资源 `_internal` 或继承的旧 `UNITFLOW_HOME`。默认 `课程资料` 与 `.unitflow/edimension` 相互分离。
- 构建在独立环境安装固定 SHA-256 的 `requirements.lock` 与 `requirements-portable.lock`；PyInstaller 6.22.3 及其构建依赖也固定版本，构建阶段不下载浏览器。
- 从公共源码白名单分阶段生成 wheel、安装受控本地 wheel，再冻结 fresh stage。拒绝把真实状态、浏览器配置、`.local-browsers` 或 `ms-playwright` 浏览器目录放入运行包；构建只复用机器 Edge。
- 三个显式诊断模式分别为本地检查、内置 Node 驱动检查、全新临时配置的 Edge `about:blank` 检查。普通启动不自动进行浏览器诊断；诊断不访问学校或复用用户 profile。

## 源码与独立复核

```powershell
$env:PYTHONPATH = 'services/backend'
.\services\backend\.venv\Scripts\python.exe -X utf8 -m unittest discover -s services/backend/tests
```

实际结果：**171 项全部通过，11.726 秒，无跳过**。其中新增 15 项便携入口检查、6 项便携打包护栏；之前 150 项继续通过。新行为有 RED→GREEN 证据，浏览器目录误捆绑护栏也先复现后修复。旧源码打包测试由 pyproject 读取版本，避免继续硬编码 0.3.0 路径。

独立复核覆盖冻结资源布局、metadata 版本、UTF-8、目录所有权、诊断、依赖锁、第三方许可和打包边界。采纳两项建议：浏览器诊断启用与生产一致的 sandbox；拒绝误捆绑浏览器目录，并按 Windows 大小写规则检查。没有为封装改动会话恢复或清理用户数据。

## 真实便携 EXE 验收

将最终 ZIP 解压到新的中文、含空格目录，在源码目录以外调用实际 `Unitflow.exe`。子进程环境只给 Windows System32 的 `PATH`，同时令 `PYTHONHOME`、`PYTHONPATH` 指向不存在的外部运行环境，并设置错误的旧 `UNITFLOW_HOME`。

实际检查结果：

1. `--help` 正常输出中文帮助，无安装或暂停。
2. `--diagnose` 返回 0.3.1、Python 3.12.14、`frozen=true`、当前解压根可写且找到 Edge。
3. `--diagnose-driver` 实际启动随包 Node 驱动，`driver_ready=true`，没有依赖 PATH 中的 Node。
4. `--diagnose-browser` 使用全新临时空配置、headless 系统 Edge 和 sandbox，仅打开 `about:blank`，`browser_ready=true`。随后关闭并清理临时配置；没有真实学校请求。
5. 诊断结束没有创建 `.unitflow` 或 `课程资料`。原独立 profile、会话实验和学校账号未被读取或修改。
6. 显式保存虚构选课、并发 5；设置落在解压根 `.unitflow`，资料默认指向同根 `课程资料`。查看记录与菜单退出正常，未运行虚构课程的同步。
7. 校验 283 个运行材料散列、37 个源码/构建输入散列和 6 个随包相对文档链接；VC runtime、Python DLL、Node、Playwright JS 资源和第三方许可完整，没有浏览器缓存、用户状态或课程附件。

执行沙箱内的第一次 Node 诊断曾超时；同一成品及受控环境在允许启动子进程的执行环境中通过。没有为绕过该限制修改成品 DLL 查找或浏览器安全配置。最终这轮检查耗时约 3.42 秒，私有摘要位于 `.local/portable-verification/latest.json`，不随包分发。

这仍是**当前开发电脑上的受控无外部工具路径验收**，不是另一台全新 Windows 电脑或 Windows Sandbox 的实际验收。测试指南保留第二台机器项目，未测不计为通过。

## 最终文件

产物位于 `dist/course-sync-v0.3.1/`，发布标签为 `course-sync-v0.3.1`。准确源码提交由发布附件 `release-manifest.json` 记录，运行文件及构建输入散列由 `runtime-manifest.json` 记录。

| 产物 | 字节 | SHA-256 |
|---|---:|---|
| `Unitflow-course-sync-0.3.1-windows-portable.zip` | 49,918,135 | `9a5aed79e8e6b4f1787faaae1e4993c1a039c3c51e2ecfa2c691d6b5979536a6` |
| `unitflow_backend-0.3.1-py3-none-any.whl` | 54,708 | `6fb87e3d3ad964d817c364178b866bca84ae7ec4eab357eb73aee5383c243b5e` |

ZIP 共 286 个文件成员；运行材料 136,899,975 字节，含 283 个文件和 10 份第三方许可文件，另附三份用户文档。约 50 MB 压缩包、137 MB 解压运行材料的主要成本是解释器及自动化依赖。以上数字不包含以后下载的课程资料或浏览器用户数据。

固定版本原始 ZIP 才是测试分发文件；不覆盖 0.3.0 标签或旧附件，也不转发任何人使用过的目录。一般测试者下载便携 ZIP，wheel 供源码集成开发者使用。

## 尚待真实测试

本轮没有访问学校、重新登录或新增真实课程下载。学校全量、多账号、密码保存后重开自动填充、实际并发提速及另一台未装开发环境的 Windows 电脑仍待测试者记录。学校网络、已有 Edge 和本人正常认证仍是使用条件。GUI、自动升级和模型功能不包含在本次免配置封装中。

使用见[使用说明](../../../使用说明.md)、[测试指南](../../../TESTING.zh-CN.md)与[ADR 0004](../../decisions/0004-portable-course-sync-runtime.md)。封装依据：[Playwright PyInstaller](https://playwright.dev/python/docs/library#pyinstaller)、[PyInstaller onedir](https://pyinstaller.org/en/stable/operating-mode.html#bundling-to-one-folder)、[冻结运行路径](https://pyinstaller.org/en/stable/runtime-information.html)。
