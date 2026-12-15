<div align="center">
  <h1><sub><img src="docs/images/logo.svg" alt="" width="36" height="36"></sub> Dealora</h1>
  <h2>一名 24 小时工作的销售员工。</h2>
  <h3>她自己找出需要你产品的公司，调研、写信，把会约好带到你面前；<br>约好一家，接着去找下一家。</h3>
  <p>开源。她跑在你自己的电脑上，用你的邮箱写信，用你选的模型思考。</p>
  <p>
    <a href="https://dealora-ai.xyz">官网</a> ·
    <a href="#她做什么">她做什么</a> ·
    <a href="#她的工作台">她的工作台</a> ·
    <a href="#快速开始">快速开始</a> ·
    <a href="#工作原理">工作原理</a> ·
    <a href="#工程亮点">工程亮点</a> ·
    <a href="#社区">社区</a>
  </p>
  <p><sub><a href="README.md">English</a> · <strong>简体中文</strong></sub></p>
  <p>
    <a href="https://github.com/Leonxu6/dealora/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/Leonxu6/dealora/actions/workflows/ci.yml/badge.svg"></a>
    <a href="https://github.com/Leonxu6/dealora/releases"><img alt="版本" src="https://img.shields.io/github/v/release/Leonxu6/dealora?include_prereleases&labelColor=27272a&color=4f46e5"></a>
    <a href="LICENSE"><img alt="许可证：Apache-2.0" src="https://img.shields.io/badge/license-Apache--2.0-52525b?labelColor=27272a"></a>
    <a href="https://chat.whatsapp.com/CwvYfulp3Fd4Ucwm2PstLZ"><img alt="在 WhatsApp 上聊" src="https://img.shields.io/badge/chat-WhatsApp-25d366?labelColor=27272a&logo=whatsapp&logoColor=white"></a>
    <img alt="可以在 macOS、Linux、Windows 和 Docker 上运行" src="https://img.shields.io/badge/runs%20on-macOS%20·%20Linux%20·%20Windows%20·%20Docker-52525b?labelColor=27272a">
  </p>
  <br>
</div>

<p align="center">
  <picture>
    <source media="(prefers-reduced-motion: reduce)" srcset="docs/images/tour-still.zh-CN.png">
    <img src="docs/images/tour.zh-CN.gif" alt="一次真实测试运行里她的工作台，七个画面：23:39 客户库是空的，她派三个助手去找公司；她对一家酒店的调研笔记；23:43 客户同意见面，她请老板确认时间、发日历邀请；这家烘焙店的档案，状态是已约会议；客户的回信；06:09 她提前查完下一批三家酒店，排好十七封信；她这一天的日志" width="100%">
  </picture><br>
  <sub>一次真实测试运行里她的工作台：从 23:39 客户库空空如也，到第二天早上接着干活。<br>公司名和能认出这些公司的细节都换过了。这次测试关掉了她的发信时间限制。</sub>
</p>

<p align="center">
  <a href="#快速开始"><img src="https://img.shields.io/badge/%E5%BF%AB%E9%80%9F%E5%BC%80%E5%A7%8B-4f46e5?style=for-the-badge" alt="快速开始" height="28"></a>
  <a href="https://dealora-ai.xyz"><img src="https://img.shields.io/badge/%E5%AE%98%E7%BD%91-27272a?style=for-the-badge" alt="官网" height="28"></a>
  <a href="https://github.com/Leonxu6/dealora/releases/latest"><img src="https://img.shields.io/badge/v0.2%20%E6%96%B0%E5%8A%9F%E8%83%BD-27272a?style=for-the-badge" alt="v0.2 新功能" height="28"></a>
</p>

## 是数字员工，不是要你操控的 agent

一般的 agent 等你下指令：你说一句，它做一件，做完就停。Dora 不等。她有一份工作：给你约到客户的会。怎么做，她自己
安排；白天黑夜都在做，你在不在电脑前都一样。

- **你不在，她也在干。** 她有自己的日程；一个小时没事可做，她会自己找有用的事做。回信一到她就读，白天夜里都一样；
  夜里写好的信，等上班时间再发。
- **她把事办完。** 客户答应了时间，她记下来、告诉你，请你确认，并从你的日历发出邀请（她看不到你的日历）。
- **约好一家，接着找下一家。** 约到会议不是她一天的结束：她回到客户名单，把其他每一家都往前推一步。
- **客户不够了，她自己去找。** 能发第一封信的公司少于 5 家时，她派助手出去（最多三个同时），调研排着队的公司，或者
  找新的公司。她找的是现在就有理由买的公司：开了第二家店、在招采购、上了新产品线。
- **只有该你定的事才来找你。** 价格、样品、她自己做不了的事：一个附带她建议的请示，工作台里有，手机上也有。

## 她做什么

上面那次运行里的五个时刻。

### 客户库是空的，她自己去找

客户库里一家都没有，她把市场分成三路（独立咖啡馆、烘焙甜品店、酒店和餐厅），每路派一个助手去找。三个助手都在两分钟内
交了差。

<p align="center">
  <img src="docs/images/feature-finds.zh-CN.png" alt="23:39 她的对话：客户库是空的，她派一个助手去找独立咖啡馆，一个去找烘焙甜品店，一个去找酒店和餐厅；三个都在两分钟内完成" width="720">
</p>

### 逐家调研：对方需要什么

写信之前，她先把这家公司查清楚：采购谁拍板、现在用什么、用量多大。每条结论都附证据；推测的标明是推测，查不到的也直说。

<p align="center">
  <img src="docs/images/feature-research.zh-CN.png" alt="她对一家酒店的调研笔记：采购权在哪一层，附证据和她的判断，标明是推测；现在用什么豆，没查到，但查到了这家的一个花钱习惯；出杯量的算法" width="600">
</p>

### 用你的邮箱写信，每封回信都读

每封第一封信只写给一家公司，以你的名义，从你自己的邮箱发出：Gmail、QQ 邮箱、163、公司自己的邮件服务器等大多数邮箱
都行（[哪些邮箱](#常见问题)）。这是一位客户回她的信：要样品、问价格，还给了一个见面时间。

<p align="center">
  <img src="docs/images/feature-email.zh-CN.png" alt="她看到的一封客户回信：三家店每周大概用 15 公斤豆子，现在的供应商最近两次都晚到；能不能先寄样品，价格区间和起订量是多少；下周三下午三点可以线上聊。下面引着她写的第一封信" width="600">
</p>

### 把会约好，带到你面前

客户给的时间是周三下午三点。她记下时间，把这家烘焙店标成"已约会议"，排好会前准备，再把事情带到你面前：确认时间，
从你的日历发出邀请。样品和价格只有你能定，她另外请示。

<p align="center">
  <img src="docs/images/feature-booked.zh-CN.png" alt="她汇报客户同意了会谈、样品和报价已经请示老板，并排好了会前准备；一张请示卡片请老板确认 12 月 16 日周三 15:00、发日历邀请，附三个选项和她的建议" width="720">
</p>

### 约好一家，接着找下一家

早上 06:09，没有人找她。趁客户还没上班，她提前查完排在后天的三家酒店，发现其中两家是同一个业主，调整了写信的先后，
把下周的信排好：一共十七封。

<p align="center">
  <img src="docs/images/feature-next.zh-CN.png" alt="06:09 她提前查三家酒店，发现两家是同一个业主、同一套采购制度，把其中一家的信推到另一家之后，排好下周的十七封信" width="720">
</p>

## 在手机上

在 Telegram 上随时问她，或者用一个备用号码连 WhatsApp。每个请示都带选项按钮；客户有意向、或者出了问题时通知你，每日
和每周的汇报也发到这里。

<p align="center">
  <picture>
    <source media="(prefers-reduced-motion: reduce)" srcset="docs/images/telegram-still.zh-CN.png">
    <img src="docs/images/telegram.zh-CN.gif" alt="手机上的 Telegram：老板问青砖巷那边现在怎么样了，Dora 根据她的记录回答；老板再发 /decisions，她列出一个等你决定的事，附三个选项和她的建议，老板点了第三个" width="420">
  </picture><br>
  <sub>Telegram 上真实的一次测试运行：等待的部分剪掉了，公司名都换过了。</sub>
</p>

## 一整夜

<p align="center">
  <picture>
    <source media="(prefers-reduced-motion: reduce)" srcset="docs/images/night-shift-still.zh-CN.png">
    <img src="docs/images/night-shift.zh-CN.gif" alt="像素风的办公室里的一个夜晚：Dora 找公司、调研其中一家、给它和另外五家写好信，凌晨两点读到一封回信并写好回复，给老板留一件要定的事，上班时间一到，把准备好的信一起发出" width="666">
  </picture><br>
  <sub>示意动画：她办公室里被加速的一个夜晚，里面的公司是虚构的。<br>她夜里写好的信等到上班时间再发：9:00 之前一封都不发。</sub>
</p>

## 她的工作台

左边是和她的一个对话；右边是她手上的一切，一个面板一个面板地看。

<table>
  <tr>
    <td width="50%" valign="top">
      <a href="docs/images/panel-decisions.zh-CN.png"><img src="docs/images/panel-decisions.zh-CN.png" alt="待你决定：一个请示、期限、她的建议和三个选项" width="100%"></a><br>
      <b>待你决定。</b>只有你能定的事，附她的建议、期限，以及你不回复时她会怎么做。
    </td>
    <td width="50%" valign="top">
      <a href="docs/images/panel-tasks.zh-CN.png"><img src="docs/images/panel-tasks.zh-CN.png" alt="任务：目前没有进行中的工作，接下来 44 项，每项都有时间和用途" width="100%"></a><br>
      <b>任务。</b>她自己排的日程：正在做什么、接下来做什么、什么时候做、做完了什么。
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <a href="docs/images/panel-customers.zh-CN.png"><img src="docs/images/panel-customers.zh-CN.png" alt="客户：58 家公司，按阶段筛选：已调研、待补联系方式、已约会议、暂时搁置、已结案" width="100%"></a><br>
      <b>客户。</b>她找到的每一家公司，按阶段排好，从"已调研"到"已约会议"。
    </td>
    <td width="50%" valign="top">
      <a href="docs/images/panel-emails.zh-CN.png"><img src="docs/images/panel-emails.zh-CN.png" alt="邮件：和这家烘焙店的每一封来往邮件，新的在上面：报价单、回信，还有一封是老板自己写的" width="100%"></a><br>
      <b>邮件。</b>每一封来往邮件，包括退信和你自己回的信。
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <a href="docs/images/panel-record.zh-CN.png"><img src="docs/images/panel-record.zh-CN.png" alt="这家烘焙店的档案：已约会议；行业、地点、是否合适、需求、依据、联系人和来源；她的下一步，每一步都有时间" width="100%"></a><br>
      <b>客户档案。</b>她对一家公司知道什么、凭什么知道、对它的下一步，还有调研笔记、来往邮件和历史。
    </td>
    <td width="50%" valign="top">
      <a href="docs/images/panel-log.zh-CN.png"><img src="docs/images/panel-log.zh-CN.png" alt="日志：今天的数字（新客户、调研、发信、回复、约到会议、完成工作）和她这一天的每一步" width="100%"></a><br>
      <b>日志。</b>她这一天的数字，和其中的每一步。
    </td>
  </tr>
</table>

## 官网

<p align="center">
  <a href="https://dealora-ai.xyz"><img src="docs/images/website.zh-CN.png" alt="dealora-ai.xyz 的首页：你下班了，她才刚开始。" width="100%"></a><br>
  <sub><a href="https://dealora-ai.xyz">dealora-ai.xyz</a>：她的一天、在手机上找她、她干活的录像、哪些事由你说了算。不想读 README 的话，看这里就够了。</sub>
</p>

## 你能得到什么

- **一次问答，配好一名为你公司工作的员工。** 卖什么、卖给谁、在哪里、可以如实对外说什么、价格怎么说、希望客户先答应的
  第一步，以及你是谁：她的信署你的名字、职位和签名。她的岗位说明、九个技能和公司资料都按你的回答生成。
- **一套她照着做的销售方法**，拆成九个技能：安排工作、按需求找公司、做市场研究、带证据调研公司、找对的联系人、写第一封信、
  处理回信、跟进、每日复盘。
- **你的邮箱，她用得小心。** 用 SMTP 发信，用 IMAP 收信。信是纯文本，接在正确的线程里，只在工作日 9:00–18:00（按她的
  时区）发出；首封每天最多 30 封（跟进和回信不算）；对方三个工作日没回就跟进。退信的公司退回"找联系人"；对方要求别再
  联系，就永远不再联系；你自己已经回过的客户，她不再回第二遍。其他的信一律跳过：不留存，不给她看，邮箱里的信也一封都
  不会被标成已读。
- **她在手机上找你：** Telegram，或者用一个备用号码连的 WhatsApp。每个请示都带选项按钮（WhatsApp 上回数字）；客户有意向、
  或者出了问题时通知你；每日和每周汇报。你在那里跟她说话，和在工作台里一样；也可以发 `/status`、`/today`、`/decisions`、
  `/pause`、`/resume`。
- **老板用的工作台。** 和她的一个对话；她手上的活，用人话实时显示；客户、每一封来往邮件、请示和她的工作日志。英文、简体、
  繁体三种界面。
- **你选的模型。** DeepSeek、通义千问、Kimi、智谱 GLM、MiniMax、OpenAI、Anthropic、Gemini、OpenRouter，或者其他任何
  OpenAI 兼容接口（豆包、硅基流动、本地的 Ollama……）。她开工之前，安装向导先拿 key 去模型服务商那里验一次。
- **每日预算**，按人民币、港币或美元算。每一次模型调用都按模型逐个计价：她自己的、她助手的，还有运行时自己的后台工作。
  过了上限不再派新助手，只有客户回信、你的消息和每日复盘还能进来。
- **一条命令安装**，支持 macOS、Linux 和 Windows，安装向导有三种语言；服务器用 Docker。可以设成你登录电脑时她自己开工。

## 快速开始

你需要：她用来思考的模型的 API key（上面任何一家都行），以及一个她能用来写信的邮箱，和这个邮箱给邮件程序用的密码：
Gmail 叫"应用专用密码"，QQ 邮箱叫"授权码"。怎么拿，安装向导会告诉你。

macOS 或 Linux，在"终端"里运行：

```bash
curl -fsSL https://raw.githubusercontent.com/Leonxu6/dealora/main/install.sh | bash
```

Windows 10 或 11，在 PowerShell 里运行（不需要管理员权限）：

```powershell
irm https://raw.githubusercontent.com/Leonxu6/dealora/main/install.ps1 | iex
```

安装程序把所有东西装进 `~/.dealora`（Windows 上是 `%USERPROFILE%\.dealora`）。Mac 和 Windows 上不用事先装任何东西
（Mac 上如果还没有 Apple 的命令行工具，它会请系统先装上）；Linux 上要有 git 和 curl。它先问语言，再列出接下来要做的几步，每一步只显示一行（完整输出记在那里的
`install.log`）。然后它的向导依次问她的模型、你的邮箱、你的公司和你自己，启动她、打开她的工作台。之后，单独运行
`dealora` 会打开一个菜单，列出你能做的事；`dealora help` 列出所有命令。也可以直接：

```bash
dealora open      # 打开工作台（每次一个新的一次性登录链接）
dealora status    # 她今天做了什么、花了多少、有什么等你处理
dealora pause     # 她不发信、不开新活，但还回你的话（dealora resume 恢复）
dealora doctor    # 逐项检查安装、她的模型、你的邮箱和手机渠道
dealora stop      # 让她停下；dealora start 再启动
```

向导的每一部分都可以单独重跑：`dealora model`、`dealora mail`、`dealora telegram`、`dealora whatsapp`。

Docker（服务器）：

```bash
git clone https://github.com/Leonxu6/dealora && cd dealora
cp .env.example .env              # 填工作台密码 DEALORA_PASSWORD
docker compose run --rm setup     # 同一个向导，在终端里问
docker compose up -d dealora      # http://localhost:9120
```

[部署](docs/deployment.md) · [配置](docs/configuration.md) · [架构](docs/architecture.md)（英文）

## 工作原理

```mermaid
flowchart LR
    boss(["你<br/>工作台 · Telegram · WhatsApp"])
    subgraph dealora["Dealora"]
        direction LR
        spine["Event Spine<br/>一条队列，优先级固定"]
        dora["Dora<br/>一条终身对话"]
        gov["Job Governor"]
        helpers["助手<br/>调研 · 找联系人 · 写信"]
        records[("业务记录<br/>客户 · 邮件 · 日程<br/>请示 · 工作单")]
        mail["邮件<br/>SMTP 发 · IMAP 收"]
    end
    mailbox[("你的邮箱")]
    boss <-- "汇报 · 请示 · 对话" --> dora
    spine -- "一次一个事件" --> dora
    dora -- "派活" --> gov --> helpers
    dora <--> records
    helpers <--> records
    records -- "发出的信" --> mail
    mail -- "回信 · 退信" --> spine
    mail <--> mailbox
    runtime["agent 运行时"]
    dealora -.-> runtime
```

框里是 Dealora 加上去的部分。下面的 agent 运行时（Hermes Agent，MIT 协议，未改动）负责跑模型、工具、她的对话、助手本身，
以及和 Telegram、WhatsApp 的连接。

## 工程亮点

把一个聊天模型变成一个能上班的人，要解决很多聊天机器人从来碰不到的问题。下面每一条都对应一个可以直接读的模块。

### Event Spine：员工是被世界叫醒的，不是被提示词叫醒的

语言模型只有被人说话时才会动。员工却要被各种事情叫醒：凌晨两点的客户回信、助手交回结果、日程到点、老板从手机上发来
一句话，或者一个小时什么都没发生。对话是单线程的，一跑就是几个星期；事件却是并发到达的；崩溃可能正好发生在"已交出"和
"已记录"之间；同一个事件喂两次，就是两封信。

系统发起的事（客户回信、退信、日程到点、请示到期、助手出了问题、客户缺下一步、闲了一个小时）都变成事件，进入一条优先级
固定的队列。紧急的（客户回信、你从手机上发来的话、欠你的答复、被你打断的那件事）只要没有我们的在途事件就立刻送进去，
排在她当前这一轮后面；例行的等她空下来再送。你在工作台里发的消息和助手交回的结果直接经运行时进来，例行事件会等它们。
每次交付带一个由（实例、事件、第几次尝试）算出来的编号，运行时同一编号绝不执行两次；调度器每 10 秒把在途事件和运行时
自己的准入记录对一遍账：没正常结束的一轮带着"先查清做到哪一步"的说明重试，崩溃时丢掉的一轮被确认掉，让对话继续往下走。
→ [`scheduler.py`](plugin/dealora/scheduler.py) · [`inbox.py`](plugin/dealora/inbox.py)

### Next-Step Invariant：提示词是建议，不变量才是保证

在提示词里写"记得安排跟进"，大多数时候管用。Dealora 把它变成系统检查的规则：她手上每一家在跟的公司，都必须
有下一步（一条提醒、一件在跑的活、一个排队的事件，或一个没结的请示）。一轮结束时立刻检查这一轮碰过的公司，另外每五分钟
全部扫一遍；缺下一步的公司变成一个事件交给她，提醒两次还没有，就作为请示转给你。
发信也是同样的思路。查重和写入在同一个 SQLite 写事务里完成，两个助手抢着发、或者事件被重喂，第一封信也只会有一封，
每封来信也只回一次。发信时间和每天首封的上限，由发信的工具检查，不交给提示词。→
[`scheduler.py`](plugin/dealora/scheduler.py) · [`store.py`](plugin/dealora/store.py) · [`tools.py`](plugin/dealora/tools.py)

### Job Governor：子 agent 就是一张空白支票

她把活交给助手时，调用在执行前就被拦下：一次塞好几件活、已经有三个助手在外面、点名的技能不存在、或者今天的预算花完了，
一律拒绝。否则就立一张工作单：助手拿到自己的规矩和简报里点名的那个技能的全文，必须按固定格式交回结果（状态和做了什么，
再加上发现了什么、改了什么、建议的下一步），由运行时校验。助手不能动她的日程，不能向你提问，也不能再派自己的助手。
跑太久、失败或者在重启中丢掉的助手会变成一个事件交给她，结果都归档到对应的工作单上。
→ [`delegation.py`](plugin/dealora/delegation.py) · [`hooks.py`](plugin/dealora/hooks.py)

### Purpose Channel：每一步都自己说明为什么

你该看到的是"查这家咖啡馆有没有在招咖啡师"，而不是 `web_search(...)`。模型拿到的工具定义里多了一个必填的 `purpose`
参数，工具执行前再把它拿掉，所以没有哪个工具知道它存在过。这段说明用你的语言写成，每次请求都一模一样地加上：写回来的
说明跟着你的语言走，模型服务商的提示缓存也照样命中。→ [`purpose.py`](plugin/dealora/purpose.py)

### Boss Protocol：你永远不是卡脖子的那个人

她在对话里写给你的话，你看到之前会先清理一遍：内部编号被去掉，回复里附上她派出的活、她的汇报和她的请示的卡片。她向你
提的请示必须带齐至少两个选项、她的建议、截止时间，以及你不回复时她会采取的默认做法，缺一样就被退回。到了截止时间，
系统通知她，她照默认做法去做。在手机上，每个选项是一个按钮（Telegram）或一个数字（WhatsApp），你的答复到她那里，
和工作台的请示卡片发过去的一模一样。
→ [`tools.py`](plugin/dealora/tools.py) · [`scrub.py`](plugin/dealora/scrub.py) · [`notifier.py`](plugin/dealora/notifier.py)

### 你的邮箱：发信要小心，只读属于她的信

她的信从你的邮箱、以你的名义发出，事先不问你，所以邮件这部分的代码很严。每封信都带上把一段往来串在一起的线程信头，
跟进接在她上一封信的线程里。发送失败的信会记下原因并告诉她，绝不算成已发。邮箱不接受密码时，所有收发都停下，直到你
重新绑定（邮件服务商在连续登录失败后会锁邮箱），并且只告诉你一次。

新来的信里，只留下和她工作有关的：回她的信（按线程信头对上），和她写过信的公司里的人发来的信。其余的一律跳过，不存，
也不给她看。不把任何信标成已读；查到哪一封按邮件编号记着，重启以后不会重复查。退信说明这个地址不能用了，公司退回
"找联系人"。她也看你的"已发送"：你自己用邮件程序回了某个客户，她知道，就不再回。→
[`mail/`](plugin/dealora/mail) · [`mailer.py`](plugin/dealora/mailer.py)

### 你的手机，同一个对话

运行时自带的 Telegram 和 WhatsApp 连接收到你的消息，插件在运行时处理之前把每一条接过来：你的话作为紧急事件进入她那一条
对话，手机上不会冒出第二个只知道一半情况的 Dora。运行时自己的命令（新建对话、换模型……）在那里一律不执行；`/status`、
`/today`、`/decisions` 直接从她的记录里作答。她的回答发回你写信的那个应用，没送到的会在一天里反复重试。→
[`phone.py`](plugin/dealora/phone.py) · [`telegram_bot.py`](plugin/dealora/telegram_bot.py) ·
[`whatsapp.py`](plugin/dealora/whatsapp.py)

### 恢复与自检：宁可大声报错，也不闭着眼干

插件启动时检查调度器依赖的运行时接口和会话库字段。缺了哪一样，调度器就一个事件也不喂，不闭着眼干，`dealora doctor`
会说清楚哪里不对。被崩溃截断的一轮会被确认掉，对应的事件重试；被崩溃打断的你的消息，会重新放回她面前；你发消息
打断的那件事，会以"接着做"的事件回到她手上。
→ [`hermes_bridge.py`](plugin/dealora/hermes_bridge.py)

### 花费管控与护栏

每日预算按你选的币种算。运行时记下每一次模型调用的 token：她自己的每一轮、助手的，还有它自己的后台工作，比如压缩她
很长的对话。运行时只认得少数几家的价格，其余一律记成免费，所以插件自己给每一次调用按模型计价，价格来自运行时保存的
公开价目 [models.dev](https://models.dev)（你在向导里填的价格优先），每分钟读一次总数。查不到价格的模型，改用 token
数做上限。过了上限，新派的助手一律拒绝，队列只放客户回信、你的消息和每日复盘；已经在跑的活可以做完，所以一天的花费
可能略超一点。对她和每一个助手，工具调用的入口有一道检查：命令行、代码和文件路径只要碰到业务库、运行时自己的数据库、
它的命令行或密钥文件，就拒绝，每次拒绝都记日志；检查本身出错，调用同样拒绝。这是按模式匹配的检查，不是沙箱。运行时
判定为危险的命令一律不执行：工作台当场拒绝。→ [`spend.py`](plugin/dealora/spend.py) ·
[`guards.py`](plugin/dealora/guards.py)

### 把一套销售方法编译成技能

[九个技能](employee/skills)把销售打法变成她和助手照着执行的流程：按公司表现出来的需求去找，而不是按行业代码；带证据调研，
每条事实注明出处；用买家的语言写信，只提一个请求；读懂回信的意图并把对话接下去；复盘时每条经验都写上依据。
她的[岗位说明](employee/SOUL.md)读起来像一份劳动合同：身份、底线，以及怎么向老板汇报。她以你的名义给客户写信，
没拿到的东西一律不答应：只有你能回答的问题，变成你桌上的一个请示。

### 一次问答，一名员工

[`wizard.py`](employee/wizard.py) 用你的语言提问，能当场验的答案当场验：模型 key 试调一次，邮箱给自己发一封测试信，
Telegram 机器人等你发来第一句话。[`onboard.py`](employee/onboard.py) 再按你的公司资料生成岗位说明、技能和公司笔记，
地区包补上只在某个市场管用的门路（第一个是香港）。模板里有谁都没定义的占位符，渲染直接停下，错字永远到不了她的提示词里；
你或她改过的文件永远不会被覆盖，新版本放进 `employee/pending/` 等你对照。[`setup.sh`](employee/setup.sh) 再一遍把整个
员工配好，可以反复运行。

### 工作台

把一个开发者用的 agent 应用改成老板的办公桌：在一个开源桌面应用之上做了 7,000 行的产品外壳（50 个文件，另有 1,700 行
测试），另外对它的 47 个文件打了补丁（+687/−191 行），几乎全部挂在同一个开关后面。上游迭代很快；升级到它的下一个版本，
只是把一个补丁重新套一遍。→ [`workbench/`](workbench)

**数字：** 20 个工具 · 9 个生命周期 hook · 2 个中间件 · 23 个工作台 RPC · 640 个测试（Python 533 个，TypeScript 94 个，JavaScript 13 个）。

## 成本与安全

- **成本。** 模型的钱你直接付给模型服务商。默认每日上限 ¥10（港币是 HK$10，选了英文就是 US$1.50）；在向导里或用一条
  命令就能改（见[配置](docs/configuration.md#what-she-spends)）。这个数是按公开价目估的，和服务商的账单可能略有出入。
- **真实的邮件，以你的名义。** 她写信事先不问你，但只在上面说的时间里发、不超过每日上限，也只写给她名单上的公司。
  `dealora pause`（或者在手机上发 `/pause`）让她什么都不发；她还会回你的话。
- **记录在你自己手里。** 所有东西都在你电脑的 `~/.dealora` 里（或你的 Docker 卷里）。她读写的内容会作为提示词发给你选的
  模型服务商，用任何托管模型都是这样。模型的 key、邮箱密码和机器人 token 存在她 profile 的 `.env` 里，只有你能读，
  运行时也不让她的终端看到。
- **护栏**如上。运行时判定为危险的命令一律拒绝：工作台开着就当场拒绝，没开着就在 30 秒后拒绝。

## 路线图

- **接下来：** 微软的邮箱（Outlook、Microsoft 365），以及用 Google 或微软账号登录、不再用应用专用密码；可替换的线索数据
  服务；英文版的岗位说明和技能；可以给她改名。
- **再往后：** 多名员工，销售之外的岗位，彼此交接工作；为团队提供云端托管。

所有没做完的事，按模块列在[路线图 issue](https://github.com/Leonxu6/dealora/issues/77) 里。

## 常见问题

**她会发真实邮件吗？** 会：从你的邮箱、以你的名义，只在工作日 9:00–18:00 发，首封每天最多 30 封。`dealora pause` 让她停止发信。

**支持哪些邮箱？** 能用 IMAP 和 SMTP 的都行：Gmail 和 Google Workspace（用应用专用密码），QQ 邮箱、163、126 等国内免费
邮箱（用授权码），腾讯企业邮、阿里企业邮，iCloud、Yahoo，以及大多数公司自己的邮件服务器。暂时不行：微软的邮箱（Outlook、
Hotmail、Live、Microsoft 365）、开了"高级保护"的 Google 账号、没有 IMAP 的 Zoho 免费邮箱。

**支持哪些模型？** 上面列的各家都行。这个版本从头到尾用 DeepSeek 测过。

**能改她的工作方式吗？** 能。直接改她 profile 里的岗位说明或任何一个技能；重新运行 setup 会保留你的修改。见[配置](docs/configuration.md)。

**Windows 能用吗？** 能。用上面那条 PowerShell 命令，64 位 Windows 10 或更新的版本都行。她在后台运行，不开窗口；
`dealora service install` 让她在你登录电脑时自己开工；`dealora` 在 PowerShell 和命令提示符里用法一样。还没在 Windows
上试过的：WhatsApp。

**为什么叫 Dora？** 她是 Dealora 自己的销售员工。客户看不到这个名字：她的信是你的信。改名的设置已经在计划里。

## 社区

欢迎加入 Dealora 的 [WhatsApp 社区群](https://chat.whatsapp.com/CwvYfulp3Fd4Ucwm2PstLZ)：随便问，分享她帮你做成的事，或者动手之前先聊聊你的点子。中英文都可以。大家都遵守[行为准则](CODE_OF_CONDUCT.md)。

## 参与贡献

欢迎提 issue 和 pull request，见 [CONTRIBUTING.md](CONTRIBUTING.md)。可以从 [good first issue](https://github.com/Leonxu6/dealora/labels/good%20first%20issue) 开始，或者[在你自己的机器上试试她](https://github.com/Leonxu6/dealora/labels/real-world%20testing)，告诉我们你看到了什么，不用写代码。所有没做完的事按模块列在[路线图 issue](https://github.com/Leonxu6/dealora/issues/77) 里。安全问题请按 [SECURITY.md](SECURITY.md) 私下报告。

## 致谢

Dealora 运行在 Nous Research 的 [Hermes Agent](https://github.com/NousResearch/hermes-agent)（MIT 协议）之上，未做改动；
工作台建在 Hermes Desktop 之上。感谢所有为它付出的人。

## 许可证

[Apache-2.0](LICENSE)。工作台补丁及其作用的上游代码适用上游的 MIT 协议（[workbench/LICENSE-HERMES](workbench/LICENSE-HERMES)），详见 [NOTICE](NOTICE)。
