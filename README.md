# DocLens

[三方案对比](REPORT_V3.md) · [V2 优化与复测](REPORT_V2.md) · [新增题对比](新增题逐项对比.csv) · 默认 provider 为 extract。旧版录像与原报告保留用于对照。

FastAPI 中文文档的本地单轮问答、四路检索对照和逐题评测。源码仓库不含模型、索引、运行环境或请求日志。首次使用先按下方复现说明运行 setup.ps1。

## 三种回答方案

同一组 20 道可答题中，DeepSeek 答对 18 道，原文抽取 14 道，Qwen 5 道。原文抽取的中位耗时为 173 ms。结果来自 AI 辅助评阅，沿用已有题目，独立人工盲评尚未完成。[实验条件与失败案例](REPORT_V3.md) · [逐题对照](三方案逐题.csv)

## 本地文件

打开“本地文件”，选择可信的文字版 PDF 或 DOCX，输入问题或关键词。服务按 BM25Plus 返回最多三段匹配原文，标出页码、段落或表格行。文件仅在本机内存中处理，不写入教程索引和请求记录，不发给 DeepSeek。单文件上限 8 MiB，PDF 最多 100 页。暂不支持扫描件识别、旧版 .doc 或跨文件问答。仅供本机使用。

## 运行

双击 start.cmd，等终端显示服务启动后打开 http://127.0.0.1:8765 。关闭终端或按 Ctrl+C 停止。接口说明在 /docs。首次请求需要加载模型。

默认使用本地原文抽取，保留 Qwen2.5-1.5B-Instruct 和可选 DeepSeek。点击回答编号可以查看片段、完整原文块和官方小节。点击“比较排名”可追踪同一片段。评测页选择记录后可查看原始问题、标注、输出和失败案例。问答只处理单次请求，不保存聊天上下文。traces 以明文保存问题和处理过程，适合本机演示，请勿输入秘密。

可选的 DeepSeek 模式从启动进程的 DEEPSEEK_API_KEY 读取密钥，模型名由 DEEPSEEK_MODEL 控制，默认 deepseek-flash。Windows 启动脚本优先读取用户环境变量，修改后重启服务。请勿把密钥写到仓库中。前端必须手动选择远端模式。远端调用会将问题及选中的官方文档片段传给服务商，可能产生费用。私有信息拒答和大文件证据规则可直接返回，无需模型调用。

## 复现

现有环境在 PowerShell 中执行下列命令。全新 Windows 环境可先运行 setup.ps1，需要 Python 3.11、Node 24、curl、NVIDIA CUDA 13 兼容驱动和可访问的包源。当前机器复用了本机已有的同版本 CUDA PyTorch，复制进独立环境，未修改其他项目。新装脚本依赖对应的 PyTorch wheel 可下载。CPU 可改用匹配的 CPU 版 torch，速度和实验基线不同。模型锁定值见 models.lock.json。权重源更新后若哈希不符，先恢复原文件或在独立版本中复核。

```powershell
$env:PYTHONUTF8='1'
$py='.\.venv\Scripts\python.exe'
& $py verify_models.py
& $py corpus.py
& $py engine.py
& $py labels.py
& $py -m pytest -q
& $py evaluate.py tune
& $py evaluate.py dev --generate CD
& $py evaluate.py test
& $py evaluate.py test --generate BD
& $py demo.py
```

评测时建议停掉网页服务以释放显存。录像要求启动网页服务并安装 Chrome、Playwright 录像组件和 ffmpeg。开发前端可在 web 下运行 npm run dev，后端监听 8765。npm run build 执行类型检查并更新 dist。

- crawl.py 首次缓存官方页，--refresh 重新抓取。manifest.json 记录成功页面、最终 URL、抓取时间、SHA-256 和快照编号。raw 下按哈希存档。离线复现实验无需重新抓取。
- corpus.py 生成 blocks.json。engine.py 以模型权重哈希和片段内容缓存向量，完整构建 SQLite 和矩阵后替换 indexes/active.json。重跑相同内容复用已有目录。qa.json 逐页列出重复块、过长块与外部引用。长代码优先保留完整语句，特别长的单条语句可能超过目标长度。模型输入上限 512 token。
- labels.py 基于 questions.json 中本快照的段落位置生成 dev.jsonl 和 test.jsonl。更换原文时需重新审核段落位置。变更分块时使用原文标识和全文匹配，无需改题。原始 12 题另存不改。
- engine.py 提供 A 关键词、B 向量、C RRF、D 重排四种模式。默认 D。POST /search 与 /ask 接收 {"query":"怎样限制查询参数长度？","mode":"D","provider":"local"}。/traces/{trace_id} 查看整次请求。/source/{index}/{chunk_id} 返回原文块。/runs 列出已完成实验。
- evaluate.py 的 --provider deepseek 可用于单独的付费评测，--no-policy 关闭规则，用于开发集对照。runs 下每次新建目录，逐题记录排名、分数、计时、上下文、模型原始返回及撤回结果。结果按模式计时，四路复用同一候选，端到端时间为该路检索与生成之和，不含网络页面渲染。配置、设备和脚本哈希见 config.json。
- review.py runs/记录名 启动人工盲评，按提示输入三个整数，可中断续评。完成后生成 grades.json，含完整答对率、引文支持率、无断言数和两组得失题号。原始 blind.json 隐去组名，keys.json 单独存放，评阅时不要打开后者。
- live.py 是冻结后补充的交互检查，对文件复读直接核对 seek(0) 原句，对部分回答和响应字段过滤证据不足给出提示。评测复现使用冻结的 answer.py。replay_dev.py 可对早期开发记录重新解析引用，沿用原计时。

旧报告中 runs 目录及日志的链接只适用于原实验机。源码包提供逐题 CSV。verify_three_ui.py 用于本机验收，需要先生成盲评页并在根目录提供含 BM25 的 DocLens 开头的 PDF 和 DOCX。

## 资料

[FastAPI 中文教程](https://fastapi.tiangolo.com/zh/tutorial/) · [向量模型](https://huggingface.co/BAAI/bge-small-zh-v1.5) · [重排模型](https://huggingface.co/BAAI/bge-reranker-base) · [本地问答模型](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct) · [DeepSeek JSON 模式](https://api-docs.deepseek.com/guides/json_mode)

详见 [实验报告](REPORT.md) 和 [标注规范](ANNOTATION.md)。



