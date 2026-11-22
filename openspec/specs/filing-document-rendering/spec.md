# filing-document-rendering Specification

## Purpose

从同一份已审定的普通发明申请稿生成可编辑的官方五书模板 DOCX 和国知局电子申请 XML ZIP，使新增输入格式可以复用文书生成逻辑。

## Requirements

### Requirement: 从申请稿生成指定产物

生成命令 SHALL 接受结构化 Markdown 或五书模板 DOCX，以同一份申请稿内容生成用户指定的五书 DOCX、XML ZIP 或二者。生成的两种产物 SHALL 保留支持范围内的文书、权项编号和引用、段落与对象顺序。

#### Scenario: 结构化 Markdown 生成两种产物
- **WHEN** 申请稿包含三类正文及适用的普通矩形表格、分式和嵌入位图附图
- **THEN** 输出模板 DOCX 和 XML ZIP 均保留上述内容，DOCX 的分式可在 Word 中编辑

#### Scenario: 选择单一产物
- **WHEN** 仅指定 DOCX 或 ZIP 的输出路径
- **THEN** 仅生成指定的文件

### Requirement: 保护现有文件并定位转换错误

生成命令 SHALL 在输入无效、对象超范围、所需依赖不可用或目标被占用时报告失败，指出能识别的源位置或路径，保留输入和既有产物。

#### Scenario: 多目标生成失败
- **WHEN** 一个目标已存在、产物无法渲染或写出失败
- **THEN** 既有文件保持完整，本次操作没有遗留部分生成的产物
