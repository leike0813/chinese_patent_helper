# filing-document-rendering Specification

## Purpose

从同一份已审定的普通发明申请稿生成可编辑的官方五书模板 DOCX 和国知局电子申请 XML ZIP，使新增输入格式可以复用文书生成逻辑。

## Requirements

### Requirement: 从申请稿生成指定产物

生成命令 SHALL 按选定的发明、实用新型或外观设计类别接受结构化 Markdown 或相应工作稿 DOCX，以同一份申请稿生成可编辑 DOCX、XML ZIP 或二者。省略类别时按发明处理。两种产物 SHALL 保留支持范围内的文书、对象及顺序。

#### Scenario: 结构化 Markdown 生成两种产物
- **WHEN** 申请稿包含三类正文及适用的普通矩形表格、分式和嵌入位图附图
- **THEN** 输出模板 DOCX 和 XML ZIP 均保留上述内容，DOCX 的分式可在 Word 中编辑

#### Scenario: 选择单一产物
- **WHEN** 仅指定 DOCX 或 ZIP 的输出路径
- **THEN** 仅生成指定的文件

#### Scenario: 从外观工作稿重新转换
- **WHEN** 使用脚本生成的外观 DOCX 作为同一申请的转换输入
- **THEN** 生成的 ZIP 保留已确认的视图、编号、代表图及简要说明

### Requirement: 保护现有文件并定位转换错误

生成命令 SHALL 在输入无效、对象超范围、所需依赖不可用或目标被占用时报告失败，指出能识别的源位置或路径，保留输入和既有产物。

#### Scenario: 多目标生成失败
- **WHEN** 一个目标已存在、产物无法渲染或写出失败
- **THEN** 既有文件保持完整，本次操作没有遗留部分生成的产物
