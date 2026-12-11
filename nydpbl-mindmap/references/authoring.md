# 单张完整 XMind 构建

Python 3.10+，仅用标准库：

```bash
python scripts/build_xmind.py assets/example.json --out /path/to/output/demo
python scripts/check_xmind.py /path/to/output/demo.xmind
```

输出 `demo.xmind`、`demo.md` 和 `demo.audit.json`。XMind **始终只有一个工作表**，包含七部分、全部层级和全部关系箭头，不生成总览或专题页。已有目标文件会停止，确认替换时加 `--overwrite`。

## 输入

根对象：
- `title`：中心问题；可选 `notes`：材料范围、时间线、核对说明等。
- `branches`：七个主题，名称和顺序与 SKILL.md 一致。
- `relationships`：可选数组，每项 `{"from":"node-a","to":"node-b","title":"促进"}`。

每个主题用 `{"id":"unique-id","title":"一个概念","notes":"证据类别和来源","children":[]}`。id、title 必填且非空；notes 可选字符串，children 可选数组。所有主题 ID 唯一，关系端点必须位于 branches 树内。病例推理融入现有节点、备注和关系，不提供单独 reasoning 工作表。完整示例见 assets/example.json。

用户指定其他一级分支标题时可用 `--allow-custom-branches`，仍要求七个一级分支。其他数量需调整生成器或 XMind 编辑，不能误称脚本已支持。

## 格式与检查

现代 XMind 是 ZIP，含 content.json、metadata.json、manifest.json。原生 topic、relationship 和 notes.plain.content 均可编辑；不是整图截图。生成后检查工作表数量等于 1、ID 唯一、备注可回读、关系端点存在，所有输入主题和关系完整保留在同一页中。

格式参照作者已有 XMind 文件，未承诺所有版本兼容。布局由 XMind 自动计算，结构校验不等于实际打开或视觉验收。PDF 应在应用中选择**单页完整画布**导出，必要时扩大页面尺寸，不能拆成多页。没有真实渲染渠道则只交 XMind 与大纲，说明布局/PDF 尚未验证。

脚本不判断医学结论，不自动删除引用或决定箭头数量。扩写时给重点节点加 children；精简时同步更新引用这些节点的 relationships。不要用原病例文件作为公开模板。
