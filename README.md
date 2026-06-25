# TXT 转 EPUB 使用说明

这个目录里有这些主要文件：

- `txt_to_epub.py`：把 `txt` 小说转换成 `epub` 的主脚本
- `role_tools.py`：辅助扫描 `txt` 或 `epub` 小说，提取候选角色名并生成 `roles.json` 模板
- `README.md`：当前说明文档

## 功能概览

这个脚本支持下面几类能力：

- 把普通 `txt` 小说转换成 `epub`
- 修改已有的半成品 `epub`
- 自动识别常见中文章节标题
- 自动识别常见卷标题
- 自动生成“卷 -> 章”的二级目录
- 添加书籍封面
- 为每章添加章节图
- 支持“全书共用一张章节图”
- 支持“每卷共用一张章节图”
- 支持“每章单独一张章节图”
- 自动高亮带引号的对白文本
- 给指定文案单独设置字体颜色和加粗
- 根据角色配置给角色名和明确说话人的对白上色

## 目录建议

推荐把小说和图片按下面方式放置：

```text
txt_to_epub/
  txt_to_epub.py
  role_tools.py
  README.md
  你的小说.txt
  roles_candidates.csv
  roles.json
  cover.jpg
  chapter.png
  volume_images/
    001.jpg
    002.jpg
```

## 基本用法

先进入目录：

```powershell
cd C:\Users\yhllsz\Desktop\txt_to_epub
```

最基础的转换命令：

```powershell
python .\txt_to_epub.py .\你的小说.txt
```

指定书名和作者：

```powershell
python .\txt_to_epub.py .\你的小说.txt --title "书名" --author "作者"
```

## 修改已有 EPUB

如果输入文件是 `.epub`，脚本会自动进入“更新模式”，不会重新从 `txt` 转换。

默认行为是保留原文件名作为最新版，并把修改前的 EPUB 自动备份为 `原文件名_pre_年月日时分秒.epub`：

```powershell
python .\txt_to_epub.py .\半成品.epub --dialogue-color "#FFD8A8"
```

执行后会得到类似下面的文件：

```text
半成品.epub
半成品_pre_20260611144659.epub
```

其中 `半成品.epub` 是修改后的最新版，`半成品_pre_20260611144659.epub` 是修改前的历史版本。

如果你明确想另存为别的文件名，可以使用 `--output`：

```powershell
python .\txt_to_epub.py .\半成品.epub --output .\另存版本.epub --dialogue-color "#FFD8A8"
```

更新已有 EPUB 的封面：

```powershell
python .\txt_to_epub.py .\半成品.epub --cover .\new_cover.jpg
```

更新已有 EPUB 的书名、作者或语言：

```powershell
python .\txt_to_epub.py .\半成品.epub --title "新书名"
python .\txt_to_epub.py .\半成品.epub --author "新作者"
python .\txt_to_epub.py .\半成品.epub --language zh-CN
```

给已有 EPUB 增加或替换全书共用章节图：

```powershell
python .\txt_to_epub.py .\半成品.epub --chapter-image .\chapter.png
```

更新模式会尽量保留 EPUB 里原有的目录、元数据和正文结构，只替换或追加下面这些内容：

| 内容 | 更新方式 |
| --- | --- |
| CSS 样式 | 追加脚本管理的章节图、对白颜色和指定文案样式 |
| 章节 XHTML | 增加或替换章节图，并给对白和指定文案加样式 |
| 封面图片 | 如果 EPUB 已有封面资源，则替换封面图片 |
| 章节图片 | 按全书、按卷或按章节规则写入图片资源 |
| 元数据 | 按需修改书名、作者、语言 |

可单独修改的项目：

| 修改项 | 关键字 | 示例 |
| --- | --- | --- |
| 书名 | `--title` | `--title "新书名"` |
| 作者 | `--author` | `--author "新作者"` |
| 语言 | `--language` | `--language zh-CN` |
| 封面 | `--cover` | `--cover .\new_cover.jpg` |
| 全书章节图 | `--chapter-image` | `--chapter-image .\chapter.png` |
| 每卷章节图 | `--volume-image-dir` | `--volume-image-dir .\volume_images` |
| 每章章节图 | `--chapter-image-dir` | `--chapter-image-dir .\chapter_images` |
| 章节图尺寸 | `--chapter-image-size` | `--chapter-image-size 90vw` |
| 对白颜色 | `--dialogue-color` | `--dialogue-color "#FFD8A8"` |
| 指定文案样式 | `--mark-text` | `--mark-text "主角名|#FFD166|bold"` |
| 清空指定文案样式 | `--clear-mark-text` | `--clear-mark-text` |

这些修改项可以单独执行，也可以组合执行。

在更新已有 EPUB 时，脚本会保留上一次由本脚本写入的章节图尺寸、对白颜色和指定文案样式；本次命令只会覆盖你显式传入的样式参数。

配置项互不干扰原则：

| 本次只修改 | 会保留 |
| --- | --- |
| `--chapter-image-size` | 已设置的 `--dialogue-color`、指定文案样式、封面、元数据、章节图 |
| `--dialogue-color` | 已设置的 `--chapter-image-size`、指定文案样式、封面、元数据、章节图 |
| `--mark-text` | 已设置的 `--chapter-image-size`、`--dialogue-color`、封面、元数据、章节图 |
| `--clear-mark-text` | 已设置的 `--chapter-image-size`、`--dialogue-color`、封面、元数据、章节图 |
| `--chapter-image` / `--chapter-image-dir` / `--volume-image-dir` | 已设置的章节图尺寸、对白颜色、指定文案样式、封面、元数据 |
| `--cover` | 已设置的章节图、章节图尺寸、对白颜色、指定文案样式、元数据 |
| `--title` / `--author` / `--language` | 已设置的封面、章节图、样式配置、指定文案样式 |

如果封面图片格式变化，例如从 `png` 换成 `jpg` 或 `gif`，脚本会同步更新 OPF 里的 `href` 和 `media-type`，避免文件扩展名和实际图片格式不一致。

## 图片规则

章节图的优先级从高到低如下：

| 优先级 | 关键字 | 作用 |
| --- | --- | --- |
| 1 | `--chapter-image-dir` | 每章单独匹配图片 |
| 2 | `--volume-image-dir` | 同一卷内的章节共用一张图 |
| 3 | `--chapter-image` | 全书所有章节共用一张图 |

说明：

- 如果你同时传了多个章节图片参数，脚本会按上表优先级选用
- 章节图会显示在章节标题上方、水平居中
- 当前默认章节图尺寸是 `35.1em`，会限制在正文宽度内，适合手机阅读器
- 建议章节图原图使用 `1:1` 比例
- 支持图片格式：`.jpg`、`.jpeg`、`.png`、`.webp`、`.gif`

自定义章节图尺寸：

```powershell
python .\txt_to_epub.py .\你的小说.txt --chapter-image .\chapter.png --chapter-image-size 90vw
python .\txt_to_epub.py .\半成品.epub --chapter-image-size 320px
```

可用尺寸单位：

| 单位 | 示例 | 说明 |
| --- | --- | --- |
| `px` | `320px` | 固定像素尺寸 |
| `em` | `35.1em` | 随阅读器字体大小缩放 |
| `rem` | `22rem` | 按根字号缩放 |
| `vw` | `90vw` | 按屏幕宽度缩放，手机上最直观 |
| `%` | `80%` | 按容器宽度缩放 |

## 对白高亮规则

脚本会自动识别常见带引号的对白，并给对白文字换色。

默认识别的形式包括：

- `“你好，我在这。”`
- `"你好，我在这。"`
- `「你好，我在这。」`
- `『你好，我在这。』`
- `‘你好，我在这。’`

默认对白颜色：

| 关键字 | 默认值 | 作用 |
| --- | --- | --- |
| `--dialogue-color` | `#08b94e` | 设置对白高亮颜色 |

自定义对白颜色示例：

```powershell
python .\txt_to_epub.py .\你的小说.txt --dialogue-color "#FFD8A8"
```

## 指定文案样式规则

如果你想给主角名、门派名、特殊称号等固定文案单独设置颜色或加粗，可以使用 `--mark-text`。

基本格式：

```text
--mark-text "文案|颜色|字重"
```

字段说明：

| 字段 | 是否必填 | 作用 | 示例 |
| --- | --- | --- | --- |
| `文案` | 必填 | 要全局匹配的文字 | `主角名` |
| `颜色` | 可选 | 设置文字颜色，留空表示不改颜色 | `#FFD166` |
| `字重` | 可选 | `bold` 表示加粗，`normal` 表示不加粗 | `bold` |

给一个文案加粗并改色：

```powershell
python .\txt_to_epub.py .\你的小说.txt --mark-text "主角名|#FFD166|bold"
```

给多个文案设置不同样式：

```powershell
python .\txt_to_epub.py .\你的小说.txt `
  --mark-text "主角名|#FFD166|bold" `
  --mark-text "女主名|#FF8FAB|bold" `
  --mark-text "门派名|#8BD3FF|normal"
```

只加粗、不改颜色：

```powershell
python .\txt_to_epub.py .\你的小说.txt --mark-text "主角名||bold"
```

只改颜色、不加粗：

```powershell
python .\txt_to_epub.py .\你的小说.txt --mark-text "主角名|#FFD166|normal"
```

修改已有 EPUB 的指定文案样式：

```powershell
python .\txt_to_epub.py .\半成品.epub --mark-text "主角名|#FFD166|bold"
```

注意：

- `--mark-text` 可以重复传入多次，不限制只能 0 或 1 个
- PowerShell 中 `|` 是特殊符号，所以整条规则必须用英文双引号包住
- 如果在已有 EPUB 上重新传入 `--mark-text`，脚本默认会追加新文案规则；如果文案相同，则用本次样式覆盖旧样式
- 如果要清空所有旧的指定文案样式，使用 `--clear-mark-text`
- 如果要先清空再设置新规则，可以同时使用 `--clear-mark-text` 和新的 `--mark-text`

追加一个新的指定文案样式，不影响已有文案：

```powershell
python .\txt_to_epub.py .\半成品.epub --mark-text "女主名|#FF8FAB|bold"
```

覆盖同一个文案的样式：

```powershell
python .\txt_to_epub.py .\半成品.epub --mark-text "主角名|#8BD3FF|normal"
```

清空所有指定文案样式：

```powershell
python .\txt_to_epub.py .\半成品.epub --clear-mark-text
```

清空旧规则后只保留本次规则：

```powershell
python .\txt_to_epub.py .\半成品.epub --clear-mark-text --mark-text "主角名|#FFD166|bold"
```

## 角色候选筛选与角色上色

角色候选筛选由 `role_tools.py` 负责，真正上色仍然由 `txt_to_epub.py` 负责。

第一步，扫描小说并生成候选角色表和角色配置模板。输入可以是 `.txt`，也可以是 `.epub`：

筛选时会自动排除明显的“角色名 + 动作/虚词”伪候选，例如已经识别出 `飞星` 后，会尽量过滤掉 `飞星想`、`飞星拱手`、`飞星也` 这类结果。

```powershell
python .\role_tools.py .\你的小说.txt --candidates .\roles_candidates.csv --config .\roles.json
```

扫描已有 EPUB：

```powershell
python .\role_tools.py .\半成品.epub --candidates .\roles_candidates.csv --config .\roles.json
```

输出文件：

| 文件 | 作用 |
| --- | --- |
| `roles_candidates.csv` | 候选角色名表，默认只写入当前排序前 `100` 条，包含出现次数、对白线索、称谓线索、取名线索、关系线索、出现章节数和示例 |
| `roles.json` | 角色配置模板，给 `txt_to_epub.py --role-config` 使用；默认只包含 `id`、`names`、`color`、`bold`、`dialogue` 五个角色字段，颜色不重复 |

第二步，打开 `roles_candidates.csv` 检查候选名单，然后编辑 `roles.json`。

`roles_candidates.csv` 列说明：

| 列 | 作用 |
| --- | --- |
| `角色名` | 自动提取出的候选名字 |
| `出现次数` | 这个名字在全文出现了多少次 |
| `对白线索次数` | 出现在 `某某道：“...”`、`“...”某某问道` 这类明确说话结构中的次数 |
| `称谓线索次数` | 出现在 `某某真人`、`某某仙子`、`某某师姐` 等称谓结构中的次数 |
| `取名线索次数` | 出现在 `名叫某某`、`唤作某某`、`暂且叫某某` 等取名结构中的次数 |
| `关系线索次数` | 出现在 `某某与某某`、`某某和某某` 这类关系结构中的次数 |
| `出现章节数` | 出现过多少个章节 |
| `评分` | 综合排序分数，越高越像重要角色 |
| `示例` | 一段原文片段，方便判断是不是误判 |

`roles.json` 示例：

```json
{
  "roles": [
    {
      "id": "feixing",
      "names": ["飞星", "青衣少年"],
      "color": "#FFD166",
      "bold": false,
      "dialogue": true
    },
    {
      "id": "yushuang",
      "names": ["玉霜"],
      "color": "#8BD3FF",
      "bold": false,
      "dialogue": true
    }
  ]
}
```

字段说明：

| 字段 | 作用 |
| --- | --- |
| `id` | 角色标识，方便自己识别 |
| `names` | 角色名和别名，命中文案都会使用同一角色颜色 |
| `color` | 角色名颜色，同时也是该角色明确对白的颜色 |
| `bold` | 角色名是否加粗，默认 `false`；设为 `true` 才会加粗 |
| `dialogue` | 是否给明确属于该角色的对白上色，默认 `true`；设为 `false` 时只给角色名上色，不给该角色对白单独上色 |

第三步，转换 TXT 时使用角色配置：

```powershell
python .\txt_to_epub.py .\你的小说.txt --role-config .\roles.json
```

修改已有 EPUB 时使用角色配置：

```powershell
python .\txt_to_epub.py .\半成品.epub --role-config .\roles.json
```

明确说话人的对白会上角色色，例如：

- `飞星道：“我回来了。”`
- `玉霜轻声道：“你终于回来了。”`
- `“路上还顺利吗？”玉霜问道。`
- `飞星看向玉霜，笑道：“还算顺利。”`

没有明确说话人的对白不会强行归属角色，仍使用默认对白颜色，避免误判。

`role_tools.py` 关键字说明：

| 关键字 | 类型 | 作用 | 示例 |
| --- | --- | --- | --- |
| `input` | 必填参数 | 要扫描的小说文件，支持 `.txt` 和 `.epub` | `.\小说.txt` 或 `.\半成品.epub` |
| `--encoding` | 可选参数 | 手动指定文本编码 | `--encoding gb18030` |
| `--candidates` | 可选参数 | 指定候选角色 CSV 输出路径 | `--candidates .\roles_candidates.csv` |
| `--config` | 可选参数 | 指定角色配置模板输出路径 | `--config .\roles.json` |
| `--candidate-limit` | 可选参数 | 限制写入 `roles_candidates.csv` 的候选数量，默认 `100`；设为 `0` 表示全部写入 | `--candidate-limit 60` |
| `--limit` | 可选参数 | 限制写入 `roles.json` 的候选数量，默认 `80` | `--limit 60` |
| `--min-count` | 可选参数 | 候选名最低出现次数，默认 `3` | `--min-count 5` |

## 常用场景

只转换文字：

```powershell
python .\txt_to_epub.py .\你的小说.txt
```

添加书籍封面：

```powershell
python .\txt_to_epub.py .\你的小说.txt --cover .\cover.jpg
```

全书共用一张章节图：

```powershell
python .\txt_to_epub.py .\你的小说.txt --chapter-image .\chapter.png
```

每卷共用一张章节图：

```powershell
python .\txt_to_epub.py .\你的小说.txt --volume-image-dir .\volume_images
```

每章单独使用一张图：

```powershell
python .\txt_to_epub.py .\你的小说.txt --chapter-image-dir .\chapter_images
```

同时设置封面和章节图：

```powershell
python .\txt_to_epub.py .\你的小说.txt --title "书名" --author "作者" --cover .\cover.jpg --chapter-image .\chapter.png
```

同时设置章节图和对白颜色：

```powershell
python .\txt_to_epub.py .\你的小说.txt --chapter-image .\chapter.png --dialogue-color "#FFD8A8"
```

同时设置章节图和章节图尺寸：

```powershell
python .\txt_to_epub.py .\你的小说.txt --chapter-image .\chapter.png --chapter-image-size 90vw
```

同时设置指定文案样式：

```powershell
python .\txt_to_epub.py .\你的小说.txt --mark-text "主角名|#FFD166|bold" --mark-text "女主名|#FF8FAB|bold"
```

使用角色配置给角色名和明确对白上色：

```powershell
python .\txt_to_epub.py .\你的小说.txt --role-config .\roles.json
```

## 卷图命名规则

`--volume-image-dir` 支持两种匹配方式：

| 命名方式 | 示例 | 说明 |
| --- | --- | --- |
| 按卷序号命名 | `001.jpg`、`002.jpg` | 第一卷用 `001.*`，第二卷用 `002.*` |
| 按卷标题命名 | `第一卷 山雨欲来.jpg` | 文件名直接对应卷标题 |

脚本默认能识别这类卷标题：

- `第一卷 山雨欲来`
- `第二部`
- `第3卷`
- `Volume 1`

转换时如果章节带有卷信息，EPUB 目录会自动生成“卷 -> 章”的二级结构。

像 `第一卷 完`、`第二卷 xxx 完`、`第三卷 敬请期待`、`下周更新` 这类卷末或更新提示不会被当成新的卷目录。

## 每章图片命名规则

`--chapter-image-dir` 支持下面这些命名形式：

| 命名方式 | 示例 |
| --- | --- |
| 纯数字 | `1.jpg` |
| 两位数字 | `01.png` |
| 三位数字 | `001.webp` |
| chapter 前缀 | `chapter_001.jpg` |
| chapter- 前缀 | `chapter-1.png` |

## 脚本关键字说明

下面这张表列出脚本里所有主要关键字和作用：

| 关键字 | 类型 | 作用 | 示例 |
| --- | --- | --- | --- |
| `input` | 必填参数 | 要转换的源 `txt` 文件路径 | `.\小说.txt` |
| `-o` / `--output` | 可选参数 | 指定输出 `epub` 路径；修改已有 EPUB 时使用它会另存为指定文件 | `-o .\小说.epub` |
| `--title` | 可选参数 | 设置书名 | `--title "凡人修仙传"` |
| `--author` | 可选参数 | 设置作者名 | `--author "忘语"` |
| `--language` | 可选参数 | 设置语言元数据 | `--language zh-CN` |
| `--encoding` | 可选参数 | 手动指定文本编码 | `--encoding gb18030` |
| `--cover` | 可选参数 | 设置 EPUB 封面图 | `--cover .\cover.jpg` |
| `--chapter-image-dir` | 可选参数 | 给每一章单独匹配章节图 | `--chapter-image-dir .\chapter_images` |
| `--chapter-image` | 可选参数 | 所有章节共用一张章节图 | `--chapter-image .\chapter.png` |
| `--chapter-image-size` | 可选参数 | 设置章节图显示尺寸，默认 `35.1em` | `--chapter-image-size 90vw` |
| `--volume-image-dir` | 可选参数 | 每卷共用一张章节图 | `--volume-image-dir .\volume_images` |
| `--dialogue-color` | 可选参数 | 设置对白高亮颜色，默认 `#08b94e` | `--dialogue-color "#FFD8A8"` |
| `--mark-text` | 可选参数，可重复 | 给指定文案设置颜色和加粗 | `--mark-text "主角名|#FFD166|bold"` |
| `--clear-mark-text` | 可选参数 | 清空已有指定文案样式；可和 `--mark-text` 组合使用 | `--clear-mark-text` |
| `--role-config` | 可选参数 | 读取角色配置，给角色名和明确说话人的对白上色 | `--role-config .\roles.json` |
| `--chapter-pattern` | 可选参数 | 自定义章节标题识别正则 | `--chapter-pattern "^第\\d+章"` |
| `--volume-pattern` | 可选参数 | 自定义卷标题识别正则 | `--volume-pattern "^第\\d+卷"` |
| `--max-title-length` | 可选参数 | 限制章节/卷标题候选的最大长度，避免误判 | `--max-title-length 80` |
| `--no-split` | 可选参数 | 不按章节拆分，整本书作为单章输出 | `--no-split` |
| `--in-place` | 可选参数 | 兼容旧命令；输入为 `.epub` 且不写 `--output` 时默认已按原文件名更新并自动备份 | `--in-place` |

## 编码建议

如果转换后出现乱码，优先试下面几种编码：

| 编码 | 适用场景 |
| --- | --- |
| `utf-8` | 大多数现代文本文件 |
| `utf-8-sig` | 带 BOM 的 UTF-8 文件 |
| `gb18030` | 常见中文小说文本 |
| `utf-16` | 某些 Windows 导出的文本 |

示例：

```powershell
python .\txt_to_epub.py .\你的小说.txt --encoding gb18030
```

## 输出规则

- 如果不写 `--output`，默认会在源文件旁边生成同名 `.epub`
- 如果输入是 `.epub` 且不写 `--output`，默认把原文件改名为 `原文件名_pre_年月日时分秒.epub`，再把最新版写回原文件名
- 如果输入是 `.epub` 且写了 `--output`，脚本会另存为你指定的输出路径，不会改动原 EPUB
- 如果不写 `--title`，默认使用源文件文件名作为书名
- 如果不写 `--author`，默认作者为 `Unknown`
- 如果不写 `--chapter-image-size`，默认章节图尺寸为 `35.1em`
- 如果不写 `--dialogue-color`，默认对白颜色为 `#08b94e`
- 如果没有识别到章节，脚本会把全文作为一个章节输出

## 故障排查

| 问题 | 可能原因 | 处理方式 |
| --- | --- | --- |
| 输出乱码 | 编码识别不正确 | 手动增加 `--encoding gb18030` 或 `--encoding utf-8` |
| 章节识别不准 | 章节标题格式比较特殊 | 自定义 `--chapter-pattern` |
| 有卷标题但目录没有卷层级 | 旧版本脚本只生成扁平章节目录 | 使用当前脚本重新从 `txt` 转换一次 |
| 卷图没生效 | 卷标题没有识别到 | 检查卷标题格式，或补充 `--volume-pattern` |
| 图片没显示 | 图片路径错误或格式不支持 | 检查文件路径和图片扩展名 |
| 章节图尺寸不合适 | 默认尺寸不符合阅读器显示效果 | 使用 `--chapter-image-size 90vw` 或 `--chapter-image-size 320px` |
| 对白没变色 | 文本没有使用常见引号包住对白 | 尽量使用 `“”`、`""`、`「」`、`『』`、`‘’` |
| 对白颜色不生效 | 颜色值格式不合法 | 使用 `#08b94e`、`#FFD8A8`、`floralwhite` 或 `rgb(255,216,168)` |
| 指定文案没有变色或加粗 | `--mark-text` 格式不正确，或 PowerShell 没有用引号包住 `|` | 使用 `--mark-text "主角名|#FFD166|bold"` |
| 想删除旧的指定文案样式 | `--mark-text` 默认是追加，不会删除旧规则 | 使用 `--clear-mark-text` |
| 角色候选里有误判 | 自动筛选只是候选，不等于最终名单 | 编辑 `roles_candidates.csv` 和 `roles.json`，删除误判角色 |
| 角色对白没有上色 | 这句对白没有明确说话人，或角色名不在 `roles.json` | 补充角色别名，或接受默认对白色 |
| 修改 EPUB 后看到一个 `_pre_时间戳.epub` 文件 | 这是脚本自动保存的修改前历史版本 | 继续使用原文件名的 `.epub`，它就是最新版 |
| 整本只生成一章 | 文本里没有被识别成章节的标题 | 检查原始章节标题，或自定义 `--chapter-pattern` |

## 一个完整示例

```powershell
python .\txt_to_epub.py .\我的小说.txt `
  --title "我的小说" `
  --author "作者名" `
  --cover .\cover.jpg `
  --chapter-image .\chapter.png `
  --chapter-image-size 90vw `
  --dialogue-color "#08b94e" `
  --mark-text "主角名|#FFD166|bold" `
  --role-config .\roles.json `
  --output .\我的小说.epub
```
