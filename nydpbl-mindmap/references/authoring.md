# 生成与局部修订

Python 3.10+，仅依赖标准库。脚本不是医学知识引擎，不替代材料阅读或实际 XMind 视觉检查。

## 输入底稿

`assets/example.json` 为纯虚构结构演示。根对象含：
- `title`：中心问题；可选 `notes`：临床解释，不能放出处或课堂管理标签。
- `branches`：按医学顺序排列的七部分；接受“病因/病因与危险因素”“症状/临床表现与体征”“预后/预后与随访”等同义标题。
- `relationships`：可选数组，元素为 `{"from":"a","to":"b","title":"解释联系"}`。

主题格式为 `{"id":"unique","title":"一个概念","children":[]}`，可选 `notes`、分支 `color:"#35738B"`、内部 `evidence:[]`。全部 ID 唯一，关系端点必须存在。临床说明可放 notes；来源位置放 evidence 或独立内部覆盖表。evidence 不导出到 XMind 或大纲，输入底稿不要作为公开附件。

默认七部分，名称可用支持的同义词；确有用户指定结构时用 `--allow-custom-branches`，允许两个以上自定义一级分支。一级标题序号会在生成时去掉；不会自动删正文的医学数字或引用样式，发现数字方括号时提示人工检查。

## 先预估，再生成

```bash
python scripts/build_xmind.py assets/example.json --out work/draft --plan-only
python scripts/build_xmind.py assets/example.json --out outputs/final --audit work/final.audit.json
python scripts/check_xmind.py outputs/final.xmind --strict
```

第一条只写内部 draft.plan.json。第二条默认只生成一个 final.xmind，audit 由显式参数写到内部目录。`--with-outline` 只在需要时增加 final.md。已有目标文件会停止；确认替换时用 `--overwrite`，输入和输出路径不得重合。

布局按每个子树的叶节点及标题估算换行数，枚举医学顺序内的连续左右分界，最小化较重一侧的相对规模。根结构为 `org.xmind.ui.map.unbalanced`，扩展 provider 同名，right-number 为字符串；各分支及后代使用 logic.right/logic.left。分界随内容变化，不固定为四右三左。报告的 estimated_line_units 不是像素或真实高度，不能证明无重叠、字体一致或实际尺寸缩短。

生成器使用低饱和配色，可通过每个分支的 color 调整。它不自动继承参考文件的完整主题或布局坐标。

## 已有文件的最小修改

```bash
python scripts/revise_xmind.py original.xmind --out outputs/revised.xmind --balance --strip-branch-numbers --audit work/revised.audit.json
```

两个修改开关可分别使用。始终写新文件，保留原文件；对原生 JSON 做目标修改，若有 content.xml，则同步标题、结构和 right-number。受保护内容比较涵盖文字、层级、ID、样式、备注和全部关系，只有请求的布局字段、一级标题序号及版本字段允许变化。其他 ZIP 资源保留；旧 Thumbnails 资源及 manifest 对应条目删除，因为旧预览不能证明新布局。

不重建 XML 全部内容，不丢弃未知字段。源文件双表示已不一致时先停止并检查，不能默默选择一份覆盖另一份。当前工具不支持 XML-only 的旧版文件，也不支持自动更新所有浮动主题/边界等特殊布局。

## 验证边界

检查 ZIP、manifest、单工作表、ID、主题、关系端点；有 JSON/XML 时比较结构、标题、ID、方向、关系和根左右设置。旧文件省略子主题 class 字段仍可读取。正常医学语义中的“来源”不是出处标签，不可全局删词。

`--strict` 另外检查明确双向布局、一级编号及课堂/出处标签。数字方括号仅作为待复核提示，必须人工确认其医学含义，不可批量盲删。报告中的 application_open_verified、visual_layout_verified 始终为 false；只有实际客户端验证才能另行说明通过。脚本不会伪造预览或 PDF。

## 内部内容检查

生成前建立“材料知识项 → 主题 ID”的覆盖表，先解决遗漏、重复与重点解释不足，再排版。内容底稿只做一次；布局修订复用原文件。数量统计不能证明内容完整或医学正确。

本次导图的节点数量、最大层级和关系数量不是新模板。七模块也可以按用户明确要求调整。最终文件未收到进一步反馈时，不把“交付过”写成“用户已确认满意”。

## 回归检查

仓库根目录运行：

```bash
python -m unittest discover -s tests -v
```

测试仅用虚构数据；真实文件只在本地工作目录做兼容与内容保留检查，不进入公开包。
