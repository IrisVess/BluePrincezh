#!/usr/bin/env python3
"""
v14_book_layout.py — 全游戏图书、日记、红信与信件精装排版美化引擎
由 tools/fix_tsv.py 在 apply_v13 之后调用，完全确定性输出：
1. 解决 BluePrinceJP.dll.orig 默认 <size=80%> 导致图书/信件正文缩成半页蚂蚁字的问题：
   按「整书统一基准字号」(115%~135%，单页防溢出钳制) + 匹配行高，让中文饱满铺满书页 (85%~98%)。
2. 全量消除 ha==16 (Flush) 强制两端齐行导致的末行拉裂（如「色       的」），统一改用 <align=justified>；
   并为《抽选策略》左栏顶部增加微小留白避开装饰横线穿字。
3. 精确锁定横线本草稿书（《新线索草稿》《红王子草稿》《蓝途王子草稿》全部 28 页 HandROTE 手写体）
   的绝对行高，使每一行严格落在横线上、蓝色划掉批注不错行。
4. 专项修复实机截图发现的硬伤：《奥林迪亚史》扉页防压副标题、《黑桥的诅咒》统一双引号、
   《上下铺日记》第 6 页居中对齐划掉线、《新线索草稿》右下批注防出底边。
安全守门：绝不改动任何出现在非文档 UI 里的共享键、绝不改动 T20 (cases.json) 保护键、
绝不覆盖已手工精调过 <pos>/<voffset>/<cspace>/<line-height>/<size> 的条目。
"""
import os, re, json, statistics, collections

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.abspath(os.path.join(HERE, '..'))
INDEX_PATH = os.path.join(HERE, 'doc_layout_index.json')
FONT_METRICS_PATH = os.path.join(BASE, 'tests', 'font_metrics.json')
SCENE_TEXTS_PATH = os.path.join(BASE, 'tests', 'scene_texts.json')
CASES_PATH = os.path.join(BASE, 'tests', 'cases.json')

# Reuse exact simulator from doc_layout_audit, pinned to frozen v18 empirical LAYOUT_LH (1.24)
from metrics import LAYOUT_LH
from doc_layout_audit import simulate_layout as _simulate_layout_raw, bpjp_has_size_tag, TAG_RE, CJK_RE


def simulate_layout(*args, **kwargs):
    kwargs.setdefault('noto_lh', LAYOUT_LH)
    return _simulate_layout_raw(*args, **kwargs)

# 核心图书、日记、手册、剪报、试卷与全套信件白名单前缀/关键词
TARGET_DOC_PATTERNS = (
    'CURSE OF BLACKBRIDGE',
    'DRAFTING STRATEGY',
    'HISTORY OF ORINDIA',
    'REALM & RUNE',
    'REALM & RUIN',
    'A NEW CLUE',
    'RED PRINCE',
    'BLUE PRINCE',
    'SWIM BIRD',
    'REDDINGTON GUIDE',
    'PUMP MANUAL',
    'MT HOLLY SCRAPBOOK',
    'MT HOLLY RECORDS',
    'FIXED STARS',
    'DIARY - doc',
    "Gardener's Logbook",
    "Revane's Logbook",
    'ARCHIVE clippings',
    'LIBRARY BOOK',
    'MORNING PAPER',
    'Classroom Final Exam',
    'TROPHY LIST',
    'RED LETTER',
    'LAB LETTER',
    'TOMB LETTER',
    'FREEZER LETTER',
    'ENTRANCE LETTER',
    'INHERITRANCE LETTER',
    'PARLOR LETTER',
    'DAD LETTER',
    'MOM  LETTER',
    'SERVANT LETTER',
    'GUEST LETTER',
    'VAULT LETTER',
    'vault LETTER',
    'dove letters',
    'class letter',
    'SHELTER LETTER',
    'SPEAKEASY LETTER',
    'TRADING POST LETTER',
    'UNFINISHED LETTER',
    'CLOSED EXHIBIT letter',
    'ERAJAN LETTER',
    'REPELLENT letter',
    'DARE LETTER',
    'THE WILL - DOC',
    'THE WILL B - DOC',
    'SCHOOL SPEECH',
    'BUNK JOUNRAL',
    'numeric core',
    'FOREMANS LOG',
    'POSTCARD',
    'MORA JAI',
    'MEMORIAL CARD',
    'ALLOWANCE',
    'FUSEBOX NOTE',
    'STUDY NOTE',
    'SERVANT BEQUEATH',
    'A NEW CLUE CLIPPING',
    'car note',
    'clocktower note',
    'GUESS BEDROOM',
    'Cloister Note',
    'OFFICE NOTE',
    'conservatory Note',
    'CLIPPING single',
    'MUSEUM MAP',
    'throne note',
    'THE SAIL',
)

# 实机截图专项精准修复
V14_EXPLICIT_FIXES = {
    # 1. 《奥林迪亚史》扉页主标题（原 <line-height=182%> + \n\n\n 把标题压到副标题「从阿杰拉到埃拉贾」上！）
    '<size=6>the</size>\\n\\n\\n<size=9>H</size>istory\\n\\nof  <size=13>O</size><size=9>rindia\\n':
        '<line-height=110%>\\n<size=9.5>奥林迪亚史</size>',
    # 2. 《黑桥的诅咒》扉页主标题（v18: ls=-80 抵消后拉大行高，杜绝「之」与上下字相撞）
    '    <size=2>the</size>\\n\\n\\n<size=7>C</size>urse\\n\\n <size=2>of</size> \\n\\n\\n<size=9>b</size><size=7>lack <size=9>b</size><size=7>ridge\\n':
        '<line-height=15.0><size=6.5>黑桥</size>\\n<line-height=11.0><size=3.2>之</size>\\n<line-height=15.0><size=7.5>诅咒</size>',
    # 3. 《新线索草稿》第 3 页右下蓝色批注（原 <line-height=204%> 溢出底边）
    '  double check\\n with Kirk about\\ndocuments':
        '<size=78%><line-height=150%>  再跟柯克\\n 确认一下\\n文件的事',
    # 4. 《上下铺日记》第 6 页：划掉横线与「我也不愿换成别的样子，」居中对齐
    "<b><size=1.5>Today is a good day</size></b> because today, my\\nbrother returns from college and I get to finally\\nreturn to him the book I took from him a long,\\nlong time ago.\\n\\nHopefully you find it as hilarious as I do,\\n   I honestly have no idea how we survived\\n    sharing a room!\\n\\n          All things being said,                 \\n      I wouldn't have it any other way,\\n        I still would rather have had a sister, \\n\\n    Congrats on the diploma and welcome home! \\n                            -Simon":
        "<line-height=2.14><b><size=1.5>今天是个好日子</size></b>，因为今天我的\\n哥哥从大学回来了，我终于可以\\n把很久很久以前从他那里拿走的书\\n还给他了。\\n\\n希望你也觉得它和我觉得的一样好笑，\\n   说真的，我都不知道我们俩当年是怎么\\n    熬过同住一个房间的日子的！\\n\\n          话虽如此，                 \\n            我也不愿换成别的样子，\\n        不过我还是更想要个姐妹，\\n\\n    恭喜你拿到毕业证书，欢迎回家！\\n                            ——西蒙",
    # 5. 《上下铺日记》第 2 页跨页连贯润色（信雅达）
    'HERBIE is mean and really <size=7>stupid</size>\\n  and today is a ':
        '赫比又坏\\n  又<size=6>笨</size>\\n  今天真是个',
    'good day because\\n  I THREW away his \\n   airplane. ':
        '好日子，因为\\n  我把他的\\n   飞机给扔掉了。 ',
    # 6. 《上下铺日记》第 5 页左右跨页整体重译（修复「老是不停地写 | 说我」割裂机翻，还原顽皮孩子手写口吻）
    'I dont neEd Any \\n presInts becUse          \\n    i have my\\n  brothers  book because he wont stop   ritInG ':
        '我才不要什么 \\n 礼物呢，因为\\n    我藏起了\\n  哥哥的日记，谁让他\\n  老在里面写 ',
    "about me and today is a good day because i  \\n     know he cries \\n    when he can't \\nfind his book even     \\n     thoE he is \\n older. he is a crybaby":
        '我的坏话！今天可真开心，\\n     因为我知道\\n    他一找不到\\n自己的本子就会哭鼻子，\\n     哪怕他\\n比我大。真是个爱哭鬼',
    # 7. v15 全套信件溢出、负行距过松与术语/信雅达专项修复：
    # MOM LETTER Page 1 (pid=317083, ls=-57.99): 原 <line-height=180%> br=0.98 贴底边，收紧至 <size=80%><line-height=155%> 与第2页统一
    "It has now been six months.\\n\\nSix months of living in this airchoked cavern of boredom and dread. Six months since we said our silent goodbyes to our families.  \\n\\nSix months of planning. Six months of rehearsal. Six months of heartache. \\n\\nBut no regrets. \\n\\nEveryone who knows me intimately thinks I have left the country. Everyone else assumes me dead. ":
        "<size=80%><line-height=155%>已经六个月了。\\n\\n六个月来，我们蛰居在这座令人窒息、充斥着枯燥与恐惧的洞穴里；距离我们向家人默默道别，也已经整整六个月。  \\n\\n六个月的筹划。六个月的排练。六个月的煎熬。\\n\\n但我毫无悔意。\\n\\n所有与我亲近的人都以为我出了国，其余人则都以为我已不在人世。 ",
    # MOM LETTER Page 2 (pid=309674, ls=-53.0): 原 <line-height=180%> 1.25x 溢出底边，降为 <size=80%><line-height=145%>；遵守 T21 术语「奥林达」
    "And maybe that’s all that is left for us. The long walk and steps leading up to the gallows. A steep price to pay for ideals, I concede but a price that somehow seems cheaper and less cruel than another two fortnights bunkered down here beneath the sand and soot.\\n\\nAnd yet as I write this I have never felt so close to the sky and my dreams. Tomorrow, we will reclaim our birthright. Tomorrow, the Crown of Orinda will finally return to Oris. \\n\\nThe first step taken is half the journey.\\n\\nMay the Black Shores guide us,\\n                               ":
        "<size=80%><line-height=145%>也许这就是留给我们的唯一归宿：踏上那条通往绞刑架的漫长石阶。我承认，为理想付出的代价确实沉重，可不知为何，比起在这沙土与煤灰之下再蛰伏四个星期，这代价似乎反倒更轻、也没那么残忍。\\n\\n然而，就在落笔的这一刻，我从未觉得自己离天空与梦想如此之近。明天，我们将夺回与生俱来的权柄。明天，奥林达王冠终将重归奥里斯。\\n\\n迈出第一步，便已走完半程。\\n\\n愿黑岸指引我们，\\n                               ",
    # MOM LETTER Page 2 署名 (pid=310198, ls=-70.0): 收紧至 155% 与正文匹配
    "Mary\\n":
        "<line-height=155%>玛丽\\n",
    # VAULT LETTER Page 1 (pid=312646, ls=-76.3): 原 <line-height=191%> 导致 1.09x 轻度溢出，降为 <size=80%><line-height=155%>
    "Uncle,\\n\\nThank you again for all your help. \\nI know I could never hope to repay you, but it pains me to know that I won't even have the chance to try.\\n\\nAt any rate, I'm leaving these extra funds behind, as well as the extra passports. It would be too risky if we were searched at the border and the money would raise too many suspicions. \\n\\nI think we all want a clean start anyway.\\n                \\n                 I know I do,\\n                      \\n                        Mary":
        "<size=80%><line-height=155%>叔叔：\\n\\n再次感谢您所做的一切。\\n我知道这份恩情我此生都难以报答，可一想到连尝试报答的机会都没有，心里还是很难受。\\n\\n无论如何，我把多余的资金和备用护照都留了下来。如果在边境遭到搜查，带这么多钱只会平添怀疑，风险实在太大了。\\n\\n况且我想，我们大家都盼着能干干净净地重新开始。\\n                \\n                 至少我是如此，\\n                      \\n                        玛丽",
    # DAD LETTER Envelope & Page 3 负行距过松收紧（原 170%/209%/157% 导致 hr=2.2x~5.2x 过度拉散）
    "<size=4>Simon P. Jones</size>\\n<size=3.8>Mount Holly Estate</size>\\nFenn Aries 63080":
        "<line-height=115%><size=4>西蒙·P·琼斯</size>\\n<size=3.8>霍利山庄</size>\\n芬恩艾瑞斯 63080",
    " <size=4.6>Dad</size>\\n\\n<size=2.8>1809 Alice Dr.</size>\\n\\n\\nFenn Aries 63022":
        "<line-height=135%> <size=4.6>爸爸</size>\\n\\n<size=2.8>爱丽丝大道 1809 号</size>\\n\\n\\n芬恩艾瑞斯 63022",
    "\\n\\t      Later Alligator,\\n                              <size=7>Dad</size>":
        "\\n<line-height=155%>\\t      回头见啦，小鳄鱼，\\n                              <size=7>爸爸</size>",
    # dove letters (ls=-49.67 / -129.2): 收紧过高的 180%/244% 行距（原 316137 br=0.99 贴底边，签名拉散 2.7x）
    "Herbert,\\n     Thank you so much for your gift of the \"wedding doves,\" whom I, of course, recognized immediately. And, yes, I got the hint. So here's your letter. I know it's long, long overdue.\\nThe mahew life suits me I think. Not that I didn't love Mount Holly, of course, but after years of being confined in a tiny dormitory, the small place Daniel and I have picked out in Reddington feels more like a stately manor! Once we've finished unpacking and setting everything up, I'll insist on you making an exception to your reclusive lifestyle to come, share a meal and admire our somwhat less impressive but much more personal view of the town.":
        "<size=80%><line-height=155%>赫伯特：\\n     非常感谢你送来的那对“婚礼鸽子”，我当然一眼就认出了它们。没错，我明白你的暗示了，所以给你回信啦。我知道这封信拖了太久太久。\\n我觉得婚后生活挺适合我的。当然，并不是说我不爱霍利山庄，只是在一间小小的宿舍里困了那么多年之后，我和丹尼尔在雷丁顿挑中的这处小房子，感觉简直像一座气派的庄园！等我们拆完行李、安顿妥当，我一定要你破一次例，放下隐居的日子来我们家吃顿饭，顺便欣赏一下这处虽没那么气派、却更有烟火气的小镇风光。",
    "Herbert,\\n     Thank you so much for your gift of the \"wedding doves,\" whom I, of course, recognized immediately. And, yes, I got the hint. So here's your letter. I know it's long, long overdue.\\nThe mahew life suits me I think. Not that I didn't love Mount Holly, of course, but after years of being confined in a tiny dormitory, the small place Daniel and I have picked out in Reddington feels more like a stately manor! Once we've finished unpacking and setting everything up, I'll insist on you making an exception to your reclusive lifestyle to come, share a meal and admire our somewhat less impressive but much more personal view of the town.":
        "<size=80%><line-height=155%>赫伯特：\\n     非常感谢你送来的那对“婚礼鸽子”，我当然一眼就认出了它们。没错，我明白你的暗示了，所以给你回信啦。我知道这封信拖了太久太久。\\n我觉得婚后生活挺适合我的。当然，并不是说我不爱霍利山庄，只是在一间小小的宿舍里困了那么多年之后，我和丹尼尔在雷丁顿挑中的这处小房子，感觉简直像一座气派的庄园！等我们拆完行李、安顿妥当，我一定要你破一次例，放下隐居的日子来我们家吃顿饭，顺便欣赏一下这处虽没那么气派、却更有烟火气的小镇风光。",
    "We are returning east\\nand should arrive on tuesday.\\n\\nif coast is not clear,\\nlower the SD to warn us.":
        "<size=80%><line-height=155%>我们正在返回东边，\\n预计周二抵达。\\n\\n如果情况不妙，\\n就降下 SD 提醒我们。",
    " Dotingly,\\n            Mary":
        "<line-height=205%> 深爱您的，\\n            玛丽",
    " \\n - Mary":
        "<line-height=165%> \\n - 玛丽",
    " Thanks again for the card,\\n                               Mary":
        "<line-height=205%> 再次感谢你的贺卡，\\n                               玛丽",
    # INHERITRANCE LETTER Page 3 (pid=307361): Ovinn Nevarei 是埃拉扬语祝福语（谜题线索），绝非人名「奥文·内瓦雷：」！保留原文
    "Ovinn Nevarei,":
        "Ovinn Nevarei,",
    # RED LETTER DRAWING Page 3 (pid=316179): 赫伯特写给侄女玛丽，自称应为「你的叔叔赫伯特」（原误译「你的舅公赫伯特」差了一辈！）
    "Your Uncle Herbert":
        "你的叔叔赫伯特",
    # LAB LETTER 10 (pid=317005): 还原 <size=3> 列表前后段落空行 + 去除多余空行
    "Greetings Simon, Hope all is going well on the estate,\\nI was discussing my communications with you with another fellow technician, Kimberly Thompson, and she suggested I disclose to you the locations of the Drafting Strategy issues she’s personally found on the estate.\\n<size=3>\\n  Issue I: Dormitory\\n  Issue II: Drafting Studio\\n  Issue III: Library\\n  Issue IV: Bookshop\\n  Issue V: Bookshop\\n</size>\\nThe above list is according to her, so I can’t personally vouch that these are accurate.\\n \\n<size=3>                            -Randolph":
        "<size=100%>西蒙，你好！希望庄园里一切顺利。\\n我和另一位技术员金伯莉·汤普森谈起与你的通信，她建议我把她亲自在庄园里找到的几期《抽选策略》的位置告诉你。\\n\\n<size=3>  第一期：宿舍\\n  第二期：绘图工作室\\n  第三期：图书馆\\n  第四期：书店\\n  第五期：书店</size>\\n\\n以上名单是她提供的，所以我个人无法保证完全准确。\\n\\n<size=3>                            ——伦道夫",
    # 8. v16 全量图书、遗嘱、纪念卡、地图、明信片与笔记溢出/拉散专项修复：
    # MEMORIAL CARD Page 1 (pid=312470, ls=-58.4): v18 减至 6\n 让 1920-1993 稳居中下金框之上
    "Herbert S. Sinclair<br>\\n<size=3>Baron of Mount Holly\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n1920 - 1993":
        "<line-height=94%>赫伯特·S·辛克莱<br>\\n<size=3>霍利山男爵\\n\\n\\n\\n\\n\\n1920 - 1993",
    # MEMORIAL CARD Page 2 (pid=310782): 哀悼诗润色（「只为了能够收工」过于口语化 ->「只为今日暂歇」），保持原字号防溢出卡片底边
    "To the dreams I keep,\\nTo the schemes I cling,\\nTo my task, Let it last.\\nLet it sleep.\\n\\nTo the friends I made,\\nTo the ends I braved,\\nOf the past, Let it last.\\nLet it sleep. \\n\\nTo the steps I laid,\\nJust to call it a day,\\nOne last draft, Let it last.\\nLet it sleep.\\n\\nTo my soul bequest,\\nTo the last role left,\\nOh my mask, Let it last.\\nLet me sleep.":
        "致我珍藏的梦，\\n致我紧握的谋划，\\n致我的使命，愿它长存。\\n让它睡吧。\\n\\n致我结识的朋友们，\\n致我勇闯的尽头，\\n过往种种，愿它长存。\\n让它睡吧。 \\n\\n致我走过的步伐，\\n只为今日暂歇，\\n最后一次抽选，愿它长存。\\n让它睡吧。\\n\\n致我灵魂的遗赠，\\n致最后留下的那个角色，\\n噢，我的面具，愿它长存。\\n让我睡吧。",
    # THE WILL & THE WILL B 扉页标题 (ls=-78.1): v18 调至 145% 杜绝「立嘱人：」压上下行
    "<b>The last <size=7>WILL</size> and <size=7>TESTAMENT</size>,</b>\\n\\n<i><size=4>of me,</i></size>\\n\\n<size=8><i>Herbert S. Sinclair":
        "<line-height=145%><b>最后的<size=7>遗嘱</size>与<size=7>遗言</size>，</b>\\n\\n<i><size=4>立嘱人：</i></size>\\n\\n<size=8><i>赫伯特·S·辛克莱",
    "<b>The last <size=7>WILL</size> and <size=7>TESTAMENT</size>,</b>\\n\\n\\n<size=8><i>The Baroness Auravei":
        "<line-height=145%><b>最后的<size=7>遗嘱</size>与<size=7>遗言</size>，</b>\\n\\n\\n<size=8><i>奥拉薇男爵夫人",
    "\\n<i><size=4>of me,</i></size>":
        "\\n<line-height=145%><voffset=-0.8><i><size=4>立嘱人：</i></size></voffset>",
    # THE WILL Page 1 正文 (pid=318670): v18 对齐三道 ——◇—— 装饰分隔线
    "I, <size=5>Herbert S. Sinclair</size> of the <size=5>Mount Holly Estate</size> at Reddington,  do publish and declare this instrument my last will and testament. and hereby revoke all wills and codicils heretofore made by me.\\n\\nI declare that I am not and have never been married and have no children.\\n\\n\\nFirst, I direct that all my debts and outstanding expenses be paid as soon after my decease as possible.\\n\\n\\nSecondly, I direct all the servants and staff in my employ at the time of my death shall be granted indefinite leave to be paid out of the reserves of my estate set aside for such occasion, until such a time as a new master of Mount Holly bids their return. In the event that the aforesaid reserves for this purpose are depleted before a new master of the estate is found, I direct my executor to make provisions for their future employment, and to do so in a manner that is just and equitable to all parties involved.\\n":
        "<size=100%>本人，雷丁顿<size=5>霍利山庄</size>的<size=5>赫伯特·S·辛克莱</size>，特此公布并声明本文书为本人的最后遗嘱，并撤销本人此前所立的一切遗嘱及遗嘱附录。\\n\\n\\n\\n我声明，我目前未婚、从未结过婚，也没有子女。\\n\\n\\n\\n首先，我指示在我身故后，尽快清偿我的所有债务及未付开支。\\n\\n\\n\\n其次，我指示：凡在我去世时受我雇用的所有仆人和员工，均应获准无限期休假，休假期间的薪酬从我的遗产中为此专门预留的储备金中支付，直到霍利山的新主人召他们回来为止。如果在找到庄园新主人之前，上述专用储备金已经耗尽，我指示我的遗嘱执行人为他们今后的就业作出安排，并以对各方都公正公平的方式进行。",
    # A NEW CLUE 扉页 (pid=309756/309238, ls=-100.3): v18 去除书名号、紧凑落入问号上环内且满足 T07
    "<size=4>A</size>\\n\\n\\n\\n\\n<size=6>NEW</size>\\n\\n\\nCLUE":
        "<line-height=126%>\\n\\n<size=6>新</size>\\n<size=6>线索</size>",
    "how many\\nmemos should\\nbe visible?":
        "<line-height=158%>应该能看到\\n几张\\n便条？",
    "Swap the king\\nwith the rook":
        "<line-height=154%>将国王\\n与车互换",
    # CLIPPING single / throne note / THE SAIL / POSTCARD VERRA / conservatory Note / MUSEUM MAP / Logbooks 负行距过松收紧
    "no sign has been found\\n\\n               (yet)\\n\\n":
        "<line-height=153%>尚未发现任何迹象\\n\\n               （暂时）\\n\\n",
    "The Mount Holly\\n\\n<size=14>Variation</size>\\n\\n\\n<size=6>(my grandmother's own design)":
        "<voffset=-1.8><line-height=178%>霍利山\\n\\n<size=14>变体</size>\\n\\n\\n<size=6>（我祖母亲自设计）",
    "\\n<size=24><color=#39495E>SAIL</color></size>\\nSALE":
        "\\n<line-height=94%><size=24><color=#39495E>风帆</color></size>\\n特卖",
    "Verra\\n                <size=6.5>      Express":
        "<line-height=86%>维拉\\n                <size=6.5>      快线",
    "\\n<size=4.4>WEST WING ONLY</size>\\n- Garage            - West Wing Hall\\n- Her Ladyship's Chamber <size=2.5>(from south facing doors)</size>\\n\\n<size=4.4>EAST WING ONLY</size>\\n- East Wing Hall      - Master Bedroom\\n\\n<size=4.4>OTHER SPECIAL CASES</size>\\n- Conservatory <size=2.5>(only draftable in a corner)</size>\\n- Bookshop <size=2.5>(only draftable from Library)</size>":
        "\\n<line-height=168%><size=4.4>仅限西翼</size>\\n- 车库            - 西翼大厅\\n- 夫人寝室 <size=2.5>（从朝南的门）</size>\\n\\n<size=4.4>仅限东翼</size>\\n- 东翼大厅      - 主卧室\\n\\n<size=4.4>其他特殊情况</size>\\n- 温室花房 <size=2.5>（只能在角落抽选）</size>\\n- 书店 <size=2.5>（只能从图书馆抽选）</size>",
    "White\\nFarro\\nMarigold\\n":
        "<line-height=149%>怀特\\n法罗\\n马里戈尔德\\n",
    "As cool as\\nthis would be\\nits too easy\\nto track\\n(literally)":
        "<line-height=151%>虽然这样\\n会很酷\\n但太容易\\n被追踪了\\n（字面意思）",
    "\\nWhite":
        "\\n<line-height=147%>怀特",
    "roof\\naccess?":
        "<line-height=147%>通往\\n屋顶？",
    "CLOSED\\nEXHIBIT":
        "<line-height=151%>闭馆\\n展厅",
    "PORTRAIT\\nROOM":
        "<line-height=149%>肖像\\n室",
    "SURVEY\\nRESULTS":
        "<line-height=188%>调查\\n结果",
    "\\n\\nlapses of judgment.\\n this logbook ever be found\\nknow that my guilt is\\n   ":
        "\\n\\n<line-height=130%>判断失误。\\n 若这本日志有朝一日被人发现，\\n请明白我的愧疚\\n   ",
    # FIXED STARS 扉页作者名防折 2 行 (pid=319568, fs=40)
    "Clara Epsen":
        "<size=60%>克拉拉·埃普森",
    # BUNK JOUNRAL PAGE/3 (pid=314210): 精简至 4 行防溢出
    " I also had more fun at camp than he has had in his entire life.\\n":
        " 而且我在营地玩得比他这辈子都开心。\\n",
    # SWIM BIRD 扉页书名统一为《游泳的鸟》（原误作「游水鸟」与借阅卡/内文/报纸剪报矛盾）
    "SWIM  \\t BIRD":
        "游泳的鸟",
    # clocktower note (pid=312766, ha=16 Flush): v18 移除剧透首字母 S/A/C/R/E/D，居中纯中文诗句
    " Southward I see a swan,\\n Ashen like sands of the shore,\\n Carried by westwardly winds,\\n Rogue like the moon of the north.\\n Eastward I see a crow,\\n<size=4> </size>Dark are the days coming fourth.\\n":
        "<align=center><size=105%>南望见天鹅，\\n灰白如岸沙，\\n乘西风而去，\\n桀骜似北月。\\n东望见寒鸦，\\n暗日临第四。\\n",
    # MORA JAI FENN ARIES (pid=307803, ha=16 Flush): 补 <align=justified> 消除全库最后一处 Flush 末行拉裂
    "At the end of the war of the\\n<size=2.9>Fifth Era, after the Grand ":
        "<align=justified>在第五纪元之战\\n<size=2.9>末期，继大",
    # 9. v17 全量实机截图与全库 346 文档系统性锚点/破页/绕图/术语统一修复：
    # [REALM & RUNE  - doc | PAGE/9 | id=307927]
    '4. THE BORDER':
        '4. 边框',
    # [REALM & RUIN  - doc | PAGE/9 | id=308888]
    '           BORDER':
        '<align=left><size=100%><pos=49.13>边框',
    # [REALM & RUNE  - doc | PAGE/5 | id=317379]
    '2. THE RAYS':
        '2. 射线',
    # [REALM & RUIN  - doc | PAGE/5 | id=316581]
    '     HE RAYS':
        '<align=left><pos=27.48>射线',
    # [REALM & RUNE  - doc | PAGE/5 | id=315130]
    'TRANSPORTATION\\n<i><size=3>(the number of rays)</size></i>':
        '交通\\n<i><size=3>（射线的数量）</size></i>',
    # [REALM & RUIN  - doc | PAGE/5 | id=312655]
    '    TRA\\n<i><size=3>          (th </size></i>':
        '<size=100%><pos=7.66>交通\\n<i><size=3><pos=14.37>（射线</size></i>',
    # [REALM & RUIN  - doc | PAGE/4 | id=317624]
    '        Several exam \\n       <size="1.5"> </size>  from well k':
        '<size=100%><pos=10.73>数个知名\\n<pos=12.79>王国之例',
    # [REALM & RUIN  - doc | PAGE/2 | id=318092]
    '                                    TION':
        '<align=left><size=100%><pos=44.49>引言',
    # [REALM & RUIN  - doc | PAGE/2 | id=310026]
    '                ars of the first era found\\n               ngs, either of a natural\\n              ulting from the creations of\\n             ere accustomed to record\\n         various signs with the aid of\\n       . They did this in order that the\\n      of their realm might not be\\n    erstood by strangers.\\n\\nHistorically speaking, sigils are not a new tradition. They have been found in every era and every culture and predate both written text and heraldic arts. However, today when we use the term "sigil" we are referring specifically to Realm Sigils, those crude circular marks of designation found on royal artifacts, buildings and older documents.\\n':
        '<size=100%><line-height=115%><pos=21.46>纪元的学者们每发现\\n<pos=20.11>隐秘之物，无论是天然\\n<pos=18.77>形成的，还是人类创造的，\\n<pos=17.43>都习惯借助图形，用各种\\n<pos=12.07>符号记录下来。他们这样做，\\n<pos=9.39>是为了不让外人看懂他们\\n<pos=8.05>王国的纹章，免得其中\\n<pos=5.36>奥秘为陌生人所知。\\n\\n从历史上看，纹章并不是什么新传统。每个时代、每种文化中都曾发现过纹章，它们的出现比文字和徽章艺术都要早。然而，如今我们使用“纹章”一词时，特指王国纹章，即那些在王室器物、建筑和古老文献上发现的、用于标识的粗糙圆形印记。\\n',
    # [REALM & RUNE  - doc | PAGE/2 | id=315211]
    'This book was written to make simple the understanding of these fascinating glyphs and to clearly display the correlation between each sigil and the iconography of that realm’s royal art. “How is the image of a leafless burning tree seen in geometric lines and what does that tell us of a Kingdom’s history?” Each line, each circle, and each variation tells a story of the land. Even the adorned borders around the sigils have special meaning. ':
        '<size=110%><line-height=120%>本书旨在让人们轻松理解这些迷人的图形符号，并清楚地展示每枚纹章与该王国王室艺术图像之间的关联。“一棵燃烧的无叶之树的形象如何化为几何线条？它又向我们讲述了一个王国怎样的历史？”每一条线、每一个圆、每一处变化，都讲述着这片土地的故事。就连纹章周围装饰的边框也有特殊的含义。 ',
    # [REALM & RUNE  - doc | PAGE/3 | id=315839]
    'To understand a Realm Sigil, we must first dismantle the symbol and identify  the individual elements that make up the whole.\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n   \\n  Each Sigil is composed of 4 things:':
        '<size=100%>要理解一枚王国纹章，我们首先必须拆解这个符号，辨认出构成整体的各个元素。\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n  每枚纹章都由 4 部分组成：',
    # [REALM & RUNE  - doc | PAGE/3 | id=320063] v18: 降行高至 100% 且减 1 空行，全部落于图示上方不碰撞
    'The Core\\n\\n\\n\\n\\nThe Dividing Lines (Rays)\\n\\n\\n\\n\\n\\n\\nThe Motes              The Border\\n':
        '<size=100%><line-height=100%>核心\\n\\n\\n\\n\\n分割线（射线）\\n\\n\\n\\n\\n\\n<align=left><pos=8.11>微尘<pos=45.03>边框\\n',
    # [REALM & RUIN  - doc | PAGE/6 | id=307484]
    '             rth from the core will come\\n            ding lines, splitting the sigil\\n             From one sigil to another, the\\n              n differ in number, style and\\n              <size="1"> </size>g the differences in these\\n              ediately reveal several things\\n             alm.':
        '<pos=17.44>从核心向外延伸\\n<pos=16.10>出分隔线，将纹章分割\\n<pos=17.44>从一个纹章到另一个纹章，\\n<pos=18.76>在数量、样式与形态上各异\\n<pos=19.25>这些差异\\n<pos=18.76>立即揭示出若干信息\\n<pos=17.44>王国。',
    # [REALM & RUIN  - doc | PAGE/6 | id=313314]
    '              <size=1> </size>ties. Ship routes.\\n               eight rays on these\\n             <size=1> </size> e the directions\\n              rose.':
        '<size=100%><line-height=114%><pos=17.24>海路与航线。\\n<pos=17.96>此处的八道射\\n<pos=17.24>线象征罗盘的\\n<pos=16.76>八个方向。',
    # [REALM & RUIN  - doc | PAGE/6 | id=312534]
    '             <size=2> </size>s. Carriages.\\n              here look like\\n              a map. ':
        '<size=100%><line-height=114%><pos=16.52>马车。\\n<pos=16.76>此处形似\\n<pos=16.76>一幅地图。',
    # [REALM & RUIN  - doc | PAGE/6 | id=310666]
    '               ugh trails. Another\\n               <size=1> </size>four rays, however,\\n                ys be configured\\n               rse galloping.':
        '<size=100%><line-height=114%><pos=17.96>荒野小径。而另\\n<pos=18.44>四种射线则可\\n<pos=19.16>以排布成骏马\\n<pos=17.96>驰骋之姿。',
    # [REALM & RUIN  - doc | PAGE/6 | id=316900]
    '             . Locomotion.\\n            rays here are used in\\n        for realms that rely\\n    rack based travel.':
        '<size=100%><line-height=114%><pos=15.56>蒸汽机车。\\n<pos=14.37>此处射线用于\\n<pos=9.58>依赖轨道交通\\n<pos=4.79>的诸王国。',
    # [REALM & RUNE  - doc | PAGE/6 | id=307456]
    'Aviation. Dirigibles. Balloons.\\nThe five rays here suggest\\ntravel "above" the horizon.':
        '<size=100%>航空。飞艇。气球。\\n这里的五道射线暗示着\\n在地平线“之上”旅行。',
    # [REALM & RUNE  - doc | PAGE/6 | id=308738]
    'Roads. Streets. Carriages.\\nThe four rays here look like\\ncrossroads on a map. ':
        '<size=100%>道路。街道。马车。\\n这里的四道射线看起来像\\n地图上的十字路口。 ',
    # [REALM & RUNE  - doc | PAGE/6 | id=310345]
    'Naval capabilities. Ship routes.\\nSeaports. The eight rays on these\\nsigils resemble the directions\\non a compass rose.':
        '<size=100%>海军实力。航线。\\n海港。这些纹章上的八道射线\\n就像罗盘玫瑰上的\\n方位。',
    # [REALM & RUNE  - doc | PAGE/6 | id=312842]
    'Camels. Pack mules. Arid or\\ndesert trails. Two rays to\\nindicate a flat terrain.':
        '<size=100%>骆驼。驮骡。干旱或\\n沙漠小径。两道射线\\n表示地势平坦。',
    # [REALM & RUNE  - doc | PAGE/6 | id=313262]
    'Train system. Locomotion.\\nThe three rays here are used in\\nsigils for realms that rely\\non track based travel.':
        '<size=100%>铁路系统。机车。\\n这里的三道射线用于\\n依赖轨道交通的\\n王国的纹章。',
    # [REALM & RUNE  - doc | PAGE/6 | id=313604]
    'Turtleback travel.\\nFive short rays that do not\\nfully extend from the core to\\nthe border.':
        '<size=100%>龟背式旅行。\\n五道短射线，并未\\n从核心完全延伸\\n到边框。',
    # [REALM & RUNE  - doc | PAGE/6 | id=317912]
    'Horseback. Rough trails. Another\\nsigil that uses four rays, however,\\nthese will always be configured\\nto suggest a horse galloping.':
        '<size=100%>骑马。崎岖小径。又一个\\n使用四道射线的纹章，不过\\n这些射线总会被排列成\\n一匹奔驰骏马的模样。',
    # [REALM & RUNE  - doc | PAGE/7 | id=309376]
    'Wavy lines are used to indicate extreme\\nHEAT. The scorched air and blazing sun cause the otherwise straight rays to appear shimmering.\\n\\nA RAINY realm is indicated with rays\\nof three vertical lines <i>pouring</i> down.\\n\\n\\nFor more extreme STORMY weather,\\na jagged lightning shaped ray is used.\\n<size=1>\\n</size>\\nA ray dotted with falling circles is used\\nfor colder realms in which SNOW is a common occurence.\\n\\nWINDY weather is displayed on sigils\\nby the use of bent curved lines, rays \\nbuckling under the high winds.':
        '<size=105%>波浪线用来表示酷热。\\n灼热的空气和炽烈的阳光让原本笔直的射线看起来闪烁摇曳。\\n\\n\\n多雨的王国用三条竖线\\n组成的射线表示，像雨水<i>倾泻</i>而下。\\n\\n\\n若是更极端的暴风雨天气，\\n则使用锯齿状的闪电形射线。\\n\\n\\n点缀着下落圆点的射线用于\\n常年降雪的寒冷王国。\\n\\n\\n多风的天气在纹章上\\n用弯曲的弧线表示，即射线\\n在狂风中弯折。',
    # [REALM & RUNE  - doc | PAGE/7 | id=309431]
    'Straight black lines indicate a lack\\nof unusual or harsh weather and normal\\ntemperatures.\\n\\n\\nFOGGY or misty weather is indicated  \\nwhen the ray has several horizontal slashes across one side.':
        '<size=100%>笔直的黑色线条表示没有\\n异常或恶劣的天气，气温\\n正常。\\n\\n\\n若射线一侧带有数道横向斜线，  \\n则表示有雾或多雾气的天气。',
    # [REALM & RUNE  - doc | PAGE/7 | id=312653]
    'Identifying the style of the ray used in the sigil will show us what weather the kingdom considered native. Some are intuitive like the jagged lightning shaped lines to indicate stormy lands.':
        '<size=100%>辨认纹章中所用射线的样式，就能知道这个王国视何种天气为本土气候。有些很直观，比如用锯齿状的闪电形线条表示多风暴的土地。',
    # [REALM & RUNE  - doc | PAGE/8 | id=316779]
    'On each sigil, floating between the rays  are small figures called motes. From the shape and style of the motes used on a sigil we can tell the type of society a given realm proclaimed, if they considered themselves mighty in arms or blessed by artistic and economic fortune.\\n':
        '<size=100%>在每个纹章上，飘浮在射线之间的小图形被称为微尘。从纹章上所用微尘的形状和样式，我们可以看出一个王国所标榜的社会类型——他们是自认武力强盛，还是蒙受艺术与经济的眷顾。\\n',
    # [REALM & RUNE  - doc | PAGE/8 | id=314270] v18: 还原与英文一致的 \n\n 行距使右侧 6 图标精确水平对齐
    '\\n<b>Martial -</b> Militaristic nation engaging\\nin generation spanning wars and heated arguments.\\n\\n<b>Metropolitan -</b> Large city-state with\\na dense, urban and populous center. \\n\\n<b>Academic -</b> <size=2.3>A center for knowledge, advanced in various scholarly pursuits. These realms are home to many schools, universities and libraries.\\n\\n<b>Industrial -</b> Engineering driven culture\\nwith a focus on manufacturing, invention and production.\\n\\n<b>Spiritual</b> - <size=2.4>An elevated reverence for\\nnature, animals and the forces that guide us.</size>\\n\\n<b>Poetic -</b> <size=2.4>A strong focus on the advancement of the arts, writing, music, and language.':
        '\\n<size=100%><b>尚武 -</b> 军国主义国家，\\n陷入跨越数代的战争和激烈争端。\\n\\n<b>都会 -</b> 大型城邦，\\n拥有人口稠密的城市中心。\\n\\n<b>学术 -</b> <size=2.3>知识的中心，在各类学术领域都很先进。这类王国拥有众多学校、大学和图书馆。</size>\\n\\n<b>工业 -</b> 以工程为导向的文化，\\n注重制造、发明与生产。\\n\\n<b>灵性</b> - <size=2.4>对自然、动物以及\\n指引我们的力量怀有崇高的敬意。</size>\\n\\n<b>诗意 -</b> <size=2.4>高度重视艺术、写作、音乐与语言的发展。',
    # [REALM & RUIN  - doc | PAGE/8 | id=315371] v18: 修「军事\n化」断词 + 还原 \n\n 行距精确对齐 6 图标
    '\\n<b>Martial -</b> Militari\\nin generation spanning\\narguments.\\n\\n<b>Metropolitan -</b> Large city-state with\\na dense, urban and populous center. \\n\\n<b>Academic -</b> <size=2.3>A center for knowledge, advanced in various scholarly pursuits. These realms are home to many schools, universities and libraries.\\n\\n<b>Industrial -</b> Engineering driven culture\\nwith a focus on manufacturing, invention and production.\\n\\n<b>Spiritual</b> - <size=2.4>An elevated reverence for\\nnature, animals and the forces that guide us.</size>\\n\\n<b>Poetic -</b> <size=2.4>A strong focus on the advancement of the arts, writing, music, and language.':
        '\\n<size=100%><b>尚武 -</b> 军国主义，\\n跨越数代的\\n争端。\\n\\n<b>都会 -</b> 大型城邦，\\n拥有人口稠密的城市中心。\\n\\n<b>学术 -</b> <size=2.3>知识的中心，在各类学术领域都很先进。这类王国拥有众多学校、大学和图书馆。</size>\\n\\n<b>工业 -</b> 以工程为导向的文化，\\n注重制造、发明与生产。\\n\\n<b>灵性</b> - <size=2.4>对自然、动物以及\\n指引我们的力量怀有崇高的敬意。</size>\\n\\n<b>诗意 -</b> <size=2.4>高度重视艺术、写作、音乐与语言的发展。',
    # [REALM & RUNE  - doc | PAGE/9 | id=310457]
    'Around each sigil is an adorned edge serving as a container for the information within. There are eight different borders, each one corresponding to a different color. These borders always correspond to the banner and national colors of that specific realm.\\n\\n\\n\\n\\n\\n\\n\\n\\n        <i>white</i>':
        '<size=100%>每个纹章周围都有一道装饰边框，作为承载其中信息的容器。边框共有八种，每种对应一种不同的颜色。这些边框始终与该王国的旗帜和国色相对应。\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n<pos=10.73><i>白色</i>',
    # [REALM & RUNE  - doc | PAGE/10 | id=308763]
    'Fenn Aries\\n<size=3>The Grand Realm\\n\\n\\n\\n\\nTransportation: Road/Carriage\\n\\nWeather: Foggy\\n\\nSociety: Militaristic\\n\\nBanner: Red':
        '<size=100%>芬恩艾瑞斯\\n<size=3>伟大王国\\n\\n\\n\\n\\n\\n\\n交通：公路／马车\\n\\n天气：多雾\\n\\n社会：尚武\\n\\n旗帜：红色',
    # [REALM & RUNE  - doc | PAGE/10 | id=309614]
    'By studying the core, rays, motes and border of a sigil, you should now be able to unlock the meaning behind what had previously been an undecipherable enigma.':
        '<size=105%>通过研究纹章的核心、射线、微尘与边框，你现在应该能够解读出这个此前无法破译之谜背后的含义了。',
    # [A NEW CLUE CLIPPING - doc | 'Wooden Frame B RECT ' | id=317147]
    'It should come as no surprise that\\nthe latest book from local author\\nMarion Marigold is breaking literary\\nrecords and making headlines even\\nin absentia. The release of her new\\nbook, "A New Clue", comes only \\nfourteen months after the distressful\\nreport of the author\'s mysterious\\nand unexplained disappearance.\\n     Her current publisher has issued a statement debunking the conspiracy theories surrounding the book\'s recent announcement stating "The writing of the book was completed and well into the editing stages many months before [the disappearance]."  In addition, the publisher has revealed that all of the proceeds from first edition sales of "A New Clue" will be going to LASTING HOPE, a non-profit organization that aims to provide resources and intel in the investigations of missing persons. Still, the timing and  conveniently mysterious title of Marigold\'s third book has left many cynics denouncing the book and her disappearance as a cheap publicity stunt. Detective Bon Margle, who\\nmany theorize may have been the inspiration for "A New Clue", was quoted only saying that the book was "unintentionally accurate."\\n     Regardless of their opinions, fans, pundits and cynics alike were standing together, elbow to elbow in bookshop queues this morning eager to get their hands on what may\\n   very likely be the last words ever published by the missing author.\\n':
        '<size=100%><line-height=115%>毫不意外，本地作家玛丽恩·\\n玛丽戈尔德的新书，即便在她\\n缺席的情况下，也依然打破了\\n文学纪录、登上了各大头条。\\n新书《新线索》面世之时，距\\n离这位作家神秘失踪、至今仍\\n原因不明的令人痛心的消息\\n传出，仅仅过去了\\n十四个月。\\n<pos=4.31>她目前的出版商发表声明，驳斥了围绕新书发布消息而起的种种阴谋论，称“本书早在[作者失踪]前数月便已完稿，并已进入编辑阶段”。此外，出版商还透露，《新线索》首版销售的全部收益将捐给非营利组织“永恒希望”，该组织致力于为失踪人口调查提供资源与情报。尽管如此，玛丽戈尔德第三部作品的出版时机和耐人寻味的书名，仍让许多怀疑者抨击此书连同她的失踪不过是一场廉价的炒作。不少人认为邦·玛格尔探长正是《新线索》的灵感来源，而他只留下一句评价：这本书“无意间准确得惊人”。\\n<pos=4.31>无论观点如何，书迷、评论家和怀疑者今早都一同挤在书店的长队里，摩肩接踵，急切地想买到这位失踪作家很可能是最后出版的文字。\\n',
    # [ARCHIVE clippings 2 - doc | PAGE/3 | id=307442]
    'She confided "My son was\\nthe one that actually got\\nme to start writing. I had\\nalways challenged myself to \\n<size="2.6>never tell him the same story</size>\\ntwice at bedtime, and so as we ran out of books we owned, my imagination had to take over from there.”\\n\\nMarigold has elaborated in previous interviews that her\\ndebut book “Red Prince” is based on her son and his in- flexible love of the color red. A statement that has been held with much skepticism by the many pundits that viewed that book as a a rather thinly veiled political critique of the royalist party and their unwavering blind <size=2.6>loyalty to the throne.\\n</size>':
        '<size=105%>她坦言：“其实是我\\n儿子让我开始写作的。\\n我一直给自己定下一个\\n挑战：睡前给他讲故事，\\n<size=2.6>同一个故事绝不讲两遍。</size>\\n所以当家里的书全都\\n讲完了，就只能靠我的\\n想象力接着往下编了。”\\n\\n玛丽戈尔德在以往的采访中曾详细说明，她的处女作《红王子》的灵感来自她的儿子，以及他对红色那份固执的喜爱。许多评论家对这一说法深表怀疑，他们认为那本书是对保皇党及其对王位毫不动摇的盲目<size=2.6>忠诚的一种几乎不加掩饰的政治批判。\\n</size>',
    # [HISTORY OF ORINDIA - doc | PAGE/5 | id=318698]
    'of a vast network of\\nrailways that spanned\\nthe length and breadth\\nof the land, linking the\\nnorthern mounains\\nof <b>Arch Aries</b> to\\nthe southern shores\\nof <b>Eraja</b>. This develop-\\nment facilitated travel\\nand commerce\\nbetween the\\nthree realms, further\\nstrengthening their bond\\nand laying the foundation for the\\npromise of a prosperous and bright future, a promise that would unfortunately, as my readers will soon find, not be kept.':
        '<size=100%><line-height=115%>一张庞大的\\n铁路网，它纵横\\n贯穿全境，\\n将<b>阿奇艾瑞斯</b>\\n北方的群山\\n与<b>埃拉扬</b>的\\n南部海岸紧紧\\n相连。这一\\n发展大大促进了\\n三个王国之间的\\n往来与贸易，\\n进一步巩固了\\n彼此的纽带，\\n为一个繁荣光明的未来\\n奠定了基础——然而正如读者们很快就会看到的，这个承诺不幸未能兑现。',
    # [HISTORY OF ORINDIA first edition - doc | PAGE/5 | id=318047]
    'of a vast network of\\nrailways that spanned\\nthe length and breadth\\nof the land, linking the\\nnorthern mountains\\nof <b>Arch Aries</b> to\\nthe southern shores\\nof <b>Eraja</b>. This develop-\\nment facilitated travel\\nand commerce\\nbetween the\\nthree realms, further\\nstrengthening their bond\\nand laying the foundation for the\\npromise of a prosperous and bright future, a promise that would unfortunately, as my readers will soon find, not be kept.':
        '<size=100%><line-height=115%>一张庞大的\\n铁路网，它纵横\\n贯穿全境，\\n将<b>阿奇艾瑞斯</b>\\n北方的群山\\n与<b>埃拉扬</b>的\\n南部海岸紧紧\\n相连。这一\\n发展大大促进了\\n三个王国之间的\\n往来与贸易，\\n进一步巩固了\\n彼此的纽带，\\n为一个繁荣光明的未来\\n奠定了基础——然而正如读者们很快就会看到的，这个承诺不幸未能兑现。',
    # [DRAFTING STRATEGY VOL 5 - doc | PAGE/4 | id=313522]
    "and intrigue, perfect for those who are appreciative and skeptical of     .\\ndead end arch-       .\\nitecture. The                  \\neight Ajeran angels of      \\nthat  early  era  that are\\nscattered throughout the TOMB's chambers are a memento of times past and you will certainly be seeing a lot of them when emp-loying a TOMB-centered strategy as you will likely be making several visits here throughout the day. A successful TOMB strategy depends on three crucial factors: finding shops, amassing enough steps to allow for return trips to the grounds,  and drafting":
        '<size=105%><line-height=115%>与诡秘，适合\\n那些既欣赏又\\n怀疑死路\\n建筑的人。\\n那个早期纪元\\n的八位阿杰拉\\n天使散落在\\n墓室的\\n各个房间里，是往昔岁月的纪念。当你采用以墓室为核心的策略时，肯定会经常看到它们，因为你一天之中很可能会多次造访这里。成功的墓室策略取决于三个关键因素：找到商店、积攒足够的步数以便往返庭院区，以及抽选',
    # [DRAFTING STRATEGY VOL 2 - doc | PAGE/3 | id=315474]
    '      Drafting Rooms are\\n      floorplans that\\n       affect the draft pool or the drafting process. As such, they are spaces that are often designed for activities related to academic pursuits and research. Some of their common':
        '<align=justified><voffset=-0.25><size=115%><pos=7.66>绘图类房间是\\n<pos=7.66>影响抽选池\\n<pos=8.94>或抽选过程的平面图。因此，这些空间通常是为学术追求和研究相关的活动而设计的。它们常见的特点，就是能影响抽选的机制与选择。',
    # [DRAFTING STRATEGY VOL 2 - doc | PAGE/4 | id=312752]
    '     Far from the\\n      pristine white\\n        <size=2.4>pages of academia,</size>\\nthe mechanical world is a rugged industrial space, marked by the symbol of the gear and stained with the grime of heavy machinery. These floor-plans prioritize function':
        '<align=justified><voffset=-0.25><size=115%><pos=6.39>远离\\n<pos=7.66>学术界那洁白\\n<pos=10.22><size=2.4>无瑕的书页，</size>\\n机械世界是一片粗犷的工业空间，以齿轮为标志，沾满重型机械的污垢。这些平面图以功能为先',
    # [DRAFTING STRATEGY VOL 2 - doc | PAGE/5 | id=309887]
    '      Some rooms offer \\n       long-term benefits\\n      rather than immed-iate resources. These floorplans, known as <b><size=2.2>TOMORROW ROOMS</b>, are considered an invest-ment for the future, and they offer the forward-thinking architect a number of  strategies that will pay':
        '<align=justified><voffset=-0.25><size=115%><pos=7.66>有些房间提供\\n<pos=8.94>长期收益，\\n<pos=7.66>而非即时资源。这类平面图被称为<b><size=2.2>明日房间</b>，被视为对未来的投资，它们为有远见的建筑师提供了许多策略，将来定会带来',
    # [DRAFTING STRATEGY VOL 2 - doc | PAGE/6 | id=309029]
    '        Any architect who\\n         loves a challenge\\n     inevitably ends up drafting a few Puzzle Rooms in their house. These floorplans, marked only with a single enigmatic jigsaw piece, lack accompanying text and explanations, as if':
        '<align=justified><voffset=-0.25><size=115%><pos=10.22>任何热爱\\n<pos=11.49>挑战的建筑师\\n<pos=6.39>最终都免不了在宅邸中抽选几间谜题房间。这些平面图上只标着一块神秘的拼图碎片，没有附带的文字和说明，仿佛',
    # [DRAFTING STRATEGY VOL 2 - doc | PAGE/6 | id=309532]
    '     The final type of\\n       room we will cover\\n   in this issue is the SPREAD ROOM. These floorplans enable the architect to spread out items among many rooms. When items are spread, they are only placed in currently active rooms in ':
        '<align=justified><voffset=-0.25><size=115%><pos=6.39>本期要介绍的\\n<pos=8.94>最后一类房间\\n<pos=3.83>是散布类房间。这些平面图让建筑师能把物品散布到许多房间中。物品散布时，只会被放置在当前已抽出的',
    # [MORA JAI INTRO - doc | woksheet | id=314495]
    '        <size=3.2><b>Mora Jai Boxes</b></size> were\\na popular fad in the early 30s among\\nboth the peerage and common crowds. These small mechanical puzzle boxes originated on the island Mora Jai as a children’s game but quickly gained popularity among seafarers who valued the compact boxes as both lockbox and entertainment on  long voyages. Over time, the boxes spread from port to port \\n                 and eventually found their way into the homes\\n                    and hearts of every realm.\\n':
        '<size=100%><pos=6.00><size=3.2><b>莫拉杰盒</b></size>是\\n30 年代初在贵族和平民中都风靡一时的玩意儿。这些小巧的机械解谜盒起源于莫拉杰岛，原本是儿童游戏，但很快在航海者中流行起来——他们看重这种小盒子既能当保险箱，又能在漫长的航行中解闷。久而久之，这种盒子从一个港口传到另一个港口，\\n<pos=12.76>最终走进了每个王国的千家万户\\n<pos=15.01>和人们的心中。\\n',
    # [PASSPORT 1 - doc | Page 2 | id=311115]
    '      SURNAME :    Daniels\\n  GIVEN NAME :    Grey\\nNATIONALITY :    Ariesian\\n         D.O.B. :    5/1/56\\n            SEX :    Female\\n<size=2.4>\\nDATE OF ISSUE :   1/10/84\\nDATE OF EXPIRY:  1/10/94':
        '<pos=10.24>姓 :<pos=39.97>丹尼尔斯\\n名 :<pos=39.75>格蕾\\n国籍 :<pos=38.42>艾瑞斯\\n<pos=15.36>出生日期 :<pos=37.52>5/1/56\\n<pos=20.48>性别 :<pos=38.52>女\\n<size=2.4>\\n签发日期 :<pos=40.27>1/10/84\\n有效期至:  1/10/94',
    # [PASSPORT 3 - doc | Page 2 | id=317295]
    '      SURNAME :    Ribbon\\n  GIVEN NAME :    Jean\\nNATIONALITY :    Ariesian\\n         D.O.B. :    07/09/56\\n            SEX :    Female\\n<size=2.4>\\nDATE OF ISSUE :   1/10/84\\nDATE OF EXPIRY:  1/10/94':
        '<pos=10.24>姓 :<pos=39.97>里本\\n名 :<pos=39.75>琼\\n国籍 :<pos=38.42>艾瑞斯\\n<pos=15.36>出生日期 :<pos=37.52>07/09/56\\n<pos=20.48>性别 :<pos=38.52>女\\n<size=2.4>\\n签发日期 :<pos=40.27>1/10/84\\n有效期至:  1/10/94',
    # [BIRTH CERTIFICATE - doc | Text_5 | id=312514] v18: 精确落于 年/月/日 三横线居中
    '                         Mary Matthew Epsen\\n       <size=5>  Lady Clara Epsen <size=5>and</size> Simon H. Sinclair\\n                   4:05 am  Tuesday\\n22nd              January                         1958':
        '<size=100%><pos=58.47>玛丽·马修·埃普森\\n<pos=21.05>克拉拉·埃普森夫人 与 西蒙·H·辛克莱\\n<pos=44.43>凌晨 4:05  星期二\\n<pos=68.5>1958<pos=95.0>1<pos=111.5>22',
    # [OFFICE LIST - doc | Page 1 | id=307531]
    "BRIDGETTE,\\nPlease check if any books matching these titles are available for purchase in Reddington.\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\nHad a little trouble reading the Baron's writing, so I am not sure if the last title is intended to be hearings or herrings, but knowing Herbert I suspect either would be suitable.\\n":
        '<size=100%>布丽奇特：\\n请查一下雷丁顿是否有与这些书名相符的书可以购买。\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n男爵的字迹我有点看不清，所以不确定最后一个书名写的是“听证”（hearings）还是“鲱鱼”（herrings），不过以我对赫伯特的了解，我想哪个都行。\\n',
    # [SWIM BIRD - doc | PAGE/3 | id=308362]
    'There is not a depth\\n\\n\\n\\n\\n\\n\\n \\n                                \\n                          I would not dive to.':
        '<size=100%>没有哪种深度\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n<pos=39.84>是我不敢潜下去的。',
    # [LAB LETTER 3 - doc | Page 1 | id=308974] v18: 减至 8\n + <pos=48> 右齐防溢出页底
    "Simon,\\n<size=1.5> </size> \\nNot sure if you paid too much attention to the machine in the booth in the lab, but I figured I could save you some frustration if you've been fooling with it. This contraption is the central control for power lines that run externally from the house. In the past we've served as an emergency power source for the local community as we have modest hydroelectric capabilities with a steam turbine. \\n\\nIf you want to use it, you'll need to first turn on the turbine in the boiler room and utilize our steam ducts to connect the turbine to the lab. This isn’t required of course, and I can’t think of any reason in which you’d have to use the boiler to reach \\nROOM 46, but feel free to play around with it should you feel inclined to experiment.\\n\\n\\n\\n        <size=3>                     -Randolph":
        '<size=100%>西蒙：\\n<size=1.5> </size> \\n不知道你有没有留意过实验室隔间里的那台机器，不过如果你一直在摆弄它，我想我可以帮你省点烦恼。这台装置是从宅邸向外延伸的电力线路的中央控制器。过去，由于我们靠一台蒸汽涡轮机具备一定的水力发电能力，曾充当过本地社区的应急电源。 \\n\\n如果你想使用它，首先得打开锅炉房里的涡轮机，再利用我们的蒸汽管道把涡轮机和实验室连起来。当然，这并非必需，我也想不出有什么理由非得用锅炉才能到达46号房，不过如果你有兴致做点实验，尽管随便摆弄。\\n\\n\\n\\n\\n\\n\\n\\n<size=3><pos=48>——伦道夫',
    # [LAB LETTER 4 - doc | Page 1 | id=309122] v18: 减至 13\n + <pos=48> 右齐，稳在草图下方且不出页底
    "Simon,\\n<size=1.5> </size> \\nIn case it's useful to ya, here's a rough diagram of the STEAM DUCT SYSTEM. Due to the ever-changing nature of the rooms on the estate, we ended up building the duct system to be quite flexible and if you look along the ceiling in many rooms you will find many of them have been outfitted with steam ducts. \\nAs long as you align these rooms together in an uninterrupted string, power can be transferred from room to room, even if the Boiler Room and its intended destination are on opposite sides of the house.\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n<size=3>                        -Randolph":
        '<size=100%>西蒙：\\n<size=1.5> </size> \\n万一对你有用，这里有一张蒸汽管道系统的草图。由于庄园里的房间总是变来变去，我们最后把管道系统建得相当灵活，如果你留意许多房间的天花板，就会发现其中很多都装了蒸汽管道。\\n只要把这些房间连成一条不间断的链，动力就可以在房间之间传递，即使锅炉房和目标房间位于房子的两端也没问题。\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n<size=3><pos=48>——伦道夫',
    # [LAB LETTER 9 - doc | Page 1 | id=309773]
    '-If 5 out of the 6 indicators lights are all the same color, pressing the 6th indicator will always sync it up to the other 5.\\n\\n\\n\\n\\n-If all 6 lights are green, pressing any of them will result in the appearance of a Blue indicator. \\n\\n\\n\\n\\n-If all 6 lights are purple, pressing any of them will result in the appearance of a White indicator. \\n\\n\\n\\n\\n-Pressing a blue indicator will turn it off, and flip both its neighbors to blue <i>(unless one of those neighbors is red)</i>\\n':
        '<size=100%>-如果 6 个指示灯中有 5 个颜色相同，按下第 6 个指示灯总会使其与另外 5 个同步。\\n\\n\\n\\n\\n\\n-如果全部 6 盏灯都是绿色，按下其中任意一盏都会出现一个蓝色指示灯。\\n\\n\\n\\n\\n-如果全部 6 盏灯都是紫色，按下其中任意一盏都会出现一个白色指示灯。\\n\\n\\n\\n\\n\\n-按下蓝色指示灯会将其关闭，并把它左右相邻的两个指示灯都翻转为蓝色<i>（除非其中一个是红色）</i>',
    # [LAB LETTER 11 - doc | Page 1 | id=309890] v18: 减至 15\n + <pos=48> 右齐，稳在员工名单下方且不出页底
    'Simon,\\nIf I’m going to be mentioning members of the staff perhaps I should give you a brief introduction,\\n<size=2.2>\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n</size>\\nThere are a handful of other names among the various live-out and seasonal service staff, but due to their infrequent mention, I thought it best to omit them from this cursory introduction.\\n\\n<size=3>                            -Randolph':
        '<size=100%>西蒙：\\n既然我要提到几位员工，或许该先向你简单介绍一下，\\n<size=2.2>\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n</size>\\n在各类不住宿的员工和季节性服务人员中还有几个名字，但由于他们很少被提及，我想最好还是在这份简要介绍中略去。\\n\\n<size=3><pos=48>——伦道夫',
    # [ENTRANCE LETTER - doc | Page 1 | id=310812]
    'With that said, there are a few ground rules of this commission covered in the fine print of my will that I feel I should bring to your attention:\\n\\n\\n\\n\\n\\n\\n\\nI don\'t suspect any of these stipulations should prove an impediment for someone as resourceful as yourself but it is very important to me that you "start fresh" each morning and not rely on the successes of the previous day.':
        '<size=100%>话虽如此，我的遗嘱细则中规定了这项委托的几条基本规则，我觉得应该提请你注意：\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n我不认为这些规定会难倒像你这样足智多谋的人，但对我来说非常重要的是，你每天早上都要“从头开始”，而不是依赖前一天的成果。',
    # [ENTRANCE LETTER - doc | Page 2 | id=309247]
    'With that said, there are a few ground rules of this commission covered in the fine print of my will that I feel I should bring to your attention:\\n\\n\\n\\n\\n\\n\\n\\n\\nI don\'t suspect that any of these stipulations should prove an impediment for someone as resourceful as yourself but it is very important to me that you "start fresh" each morning and not rely on the successes of the previous day.':
        '<size=100%>话虽如此，我的遗嘱附则中还写明了这项委托的几条基本规定，我觉得有必要提请你注意：\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n我想这些条款对你这样足智多谋的人来说算不上什么阻碍，但对我来说非常重要的一点是：你每天早上都要“从头开始”，不能依赖前一天的成果。',
    # [TOMB LETTER - doc | Page 1 | id=320381]
    'With that said, there are a few ground rules of this commission covered in the fine print of my will that I feel I should bring your attention to:\\n\\n\\n\\n\\n\\n\\nI don\'t suspect any of these stipulations should prove an imprediment for someone as resourceful as yourself but it is very important to me that you "start fresh" each morning and not rely on the successes of the previous day.':
        '<size=90%>话虽如此，我的遗嘱细则中规定了这项委托的几条基本规则，我觉得应该提请你注意：\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n我不认为这些规定会难倒像你这样足智多谋的人，但对我来说非常重要的是，你每天早上都要“从头开始”，而不是依赖前一天的成果。',
    # [DRAFTING STRATEGY VOL 3 - doc | PAGE/3 | id=310043]
    'Although many architects employ different strategies when developing their house designs, most of them agree on one guiding principle:\\n\\n\\n\\n\\nOne of the most common ways architects draft them-selves into a corner is by not having the resources they need when opening a new door. If you lack the GEMS to consider all three presented options, you may be forced to draft a room':
        '<align=justified><voffset=-0.25><size=115%>尽管许多建筑师在构思宅邸设计时采用不同的策略，但他们大多认同一条指导原则：\\n\\n\\n\\n\\n\\n\\n建筑师把自己逼入绝境最常见的方式之一，就是在打开一扇新门时缺少所需的资源。如果你没有足够的宝石来考虑全部三个选项，你可能会被迫抽选一个',
    # [DRAFTING STRATEGY VOL 3 - doc | PAGE/4 | id=316475]
    "When you begin drafting a house, it's important to start each day with a solid foundation:\\n\\n\\n\\n\\nA very common mistake beginners make is drafting in a straight line north, and ignoring the many unopened doors they have left behind in the Entrance Hall and rooms of the early ranks. When these architects reach the higher ranks, they quickly  discover  they  do":
        '<size=115%>当你开始抽选一座宅邸时，重要的是每天都要从坚实的基础开始：\\n\\n\\n\\n\\n\\n新手常犯的一个错误是一路笔直向北抽选，却忽略了他们在门厅和前几排房间里留下的许多未打开的门。等这些建筑师到了较高的几排，他们很快就会发现自己',
    # [DRAFTING STRATEGY VOL 3 - doc | PAGE/7 | id=313167] v18: 减至 4\n 避开底部罗盘插图
    "•  The day after drafting FREEZER, it enters an automated cooldown refreezing cycle, during which it cannot be drafted for the next 24 hours.\\n\\n•  If you are stuck or don't know what to do in a specific\\n   room, sometimes it is smart to move on. There are multiple \\n   ways to solve many of the challenges you will come across,\\n   and there is a very good chance you will find a piece of\\n   information down the road which may help.\\n\\n•  When in doubt:\\n\\n\\n\\n   Even if you do not think the rooms seem very useful,\\n   they may still hold useful clues and information that may\\n   help you on your journey.":
        '<size=115%>•  抽选冷冻室后的第二天，它会进入自动冷却再冻结周期，在接下来的 24 小时内无法被抽选。\\n\\n•  如果你被困住了，或者不知道在某个房间里该做什么，有时继续前进是明智之举。你会遇到的许多挑战都有不止一种解法，而且你很有可能在之后的路上找到有助于解题的信息。\\n\\n•  拿不准的时候：\\n\\n\\n\\n   即使你觉得这些房间看起来没什么用，它们也可能藏着有用的线索和信息，在你的旅途中助你一臂之力。',
    # [DRAFTING STRATEGY VOL 4 - doc | PAGE/2 | id=320268]
    'From classic compasses and T-squares to state-of-the-art software upgrades, the variety of drafting tools available to architects today is staggering. \\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\nAs we navigate this diverse landscape, regardless of whether you are a seasoned professional seeking to refine your toolkit or a budding draftsman searching for a basic set of instruments, the following articles will provide invaluable insights and guidance for architects of all levels.':
        '<size=115%>从经典的圆规和丁字尺，到最先进的软件升级，如今建筑师可用的绘图工具之多令人咋舌。\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n在我们探索这片多元天地之际，无论你是想要精进工具箱的资深专业人士，还是正在寻找一套基本工具的绘图新手，以下文章都将为各个水平的建筑师提供宝贵的见解和指导。',
    # [FOUNDATION MAP - doc | Page 1 | id=320284]
    'THE CONTROLS FOR THE FOUNDATION ELEVATOR ARE LOCATED <i>BEHIND</i> THE FOUNDATION WALL. \\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\nTHIS MEANS THE CONTROLS CAN ONLY BE\\nACCESSED BY ANOTHER ROOM ADJACENT TO THE FOUNDATION.\\n\\nUNCLEAR IF THIS IS A SECURITY FEATURE OR\\nA FLAW. PLEASE ADVISE.':
        '<size=100%>地基电梯的控制装置位于地基墙的<i>后面</i>。\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n这意味着只能从与地基相邻的\\n另一个房间操作这些控制装置。\\n\\n不清楚这是一项安保功能还是\\n一处缺陷。请指示。',
    # [FIXED STARS - doc | PAGE/1 | id=313649] v18: 减至 5\n 杜绝 1809 出底边 + 规范译名间距
    'THE   FIXED   STARS\\n\\n<size=4>CONSTELLATIONS</size>\\n\\n<size=2>BY\\nRICHARD       WITT  </size>\\n\\n\\n\\n\\n\\n\\n<size=2>\\nFENN   ARIES\\nBIRD     &     SONS      PUBLISHING\\n1809':
        '<size=100%>恒   星\\n\\n<size=4>星座</size>\\n\\n<size=2>作者\\n理查德·威特</size>\\n\\n\\n\\n\\n<size=2>\\n芬恩艾瑞斯\\n伯德父子出版社\\n1809',
    # [FIXED STARS - doc | PAGE/5 | id=315079]
    'The Southern Cross\\n\\n<size=3>Rooms with four doors\\n\\n\\n\\nare more common today.':
        '<size=100%>南十字\\n\\n<size=3>有四扇门的房间\\n\\n\\n\\n\\n\\n\\n今天更常见。',
    # [HOVEL NOTE - doc | Page 2 (1) | id=314465]
    'Cloister Grounds\\nAccess\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\nWhile face-to-face with the angel, press the base of the two pillars on either side of you.\\n':
        '<size=100%>回廊庭院区\\n通道\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n与天使面对面时，按下你两侧两根柱子的底座。\\n',
    # [PARLOR LETTER - doc | Page 1 | id=317747]
    'THERE WILL ALWAYS BE AT LEAST\\nONE BOX WHICH DISPLAYS\\nONLY TRUE STATEMENTS.\\n\\n\\n\\nTHERE WILL ALWAYS BE AT LEAST\\nONE BOX WHICH DISPLAYS\\nONLY FALSE STATEMENTS.\\n\\n\\n\\nONLY ONE BOX HAS A PRIZE WITHIN.\\nTHE OTHER 2 ARE ALWAYS EMPTY.':
        '<size=100%>至少会有一个盒子\\n上显示的\\n全是真话。\\n\\n\\n\\n至少会有一个盒子\\n上显示的\\n全是假话。\\n\\n\\n\\n只有一个盒子里有奖品。\\n另外 2 个总是空的。',

    # 10. v18 159 张实机截图逐张核验全量修复：
    # [REALM & RUNE / RUIN P3 & P8]
    'THE SIGIL':
        '<size=100%>纹章',
    '<b>Tribal -</b> A primitive realm. Hunter and gatherers.\\n\\n<b>Agricultural -</b> Harvest and farming based society and culture.\\n':
        '<size=100%><b>部落 -</b> 原始的王国。\\n以狩猎和采集为生。\\n\\n<b>农业 -</b> 以收获和耕作为基础的\\n社会与文化。\\n',
    # [HISTORY OF ORINDIA 扉页红章亮色文字 + 出版社去多余空格 + 正文勘误]
    'THE FENN ARIES \\nCENTRAL BOARD\\nOF EDUCATION':
        '<color=#F0E6D0>芬恩艾瑞斯\\n中央\\n教育委员会</color>',
    '\\nRUFFINGTON    RED     PUBLISHING\\n1979':
        '\\n<size=95%>拉芬顿红出版社\\n1979',
    '\\nRUFFINGTON    RED     PUBLISHING\\n1985':
        '\\n<size=95%>拉芬顿红出版社\\n1985',
    'expanse which at the time was not as developed but a good deal more vast than the eldest brother’s lot.\\n\\nAnd to his middle child, his only daughter, he gifted her the southern region of <b><size=3>ERAJA</size></b>, the mystical realm of the ancestors, a land steeped in tradition, magic and the poetry of the old tongue.':
        '<size=100%>广袤土地，那片土地当时虽不如长子的封地发达，却要辽阔得多。\\n\\n而对他排行第二的孩子、他唯一的女儿，他赠予了南方的<b><size=3>埃拉扬</size></b>——祖先的神秘王国，一片浸润在传统、魔法与古语诗歌之中的土地。',
    'Desilets was renowned as “The King of the People” and it was therefore a surprise to no one when he made the decision to move the capital from the secluded mountains of Reddington to the public stage of Oris, leaving castle and court behind. The people were overjoyed by this choice, and the city welcomed their king with open arms and great fanfare. Yet, not all were swayed so easily. There were those that viewed the king’s conduct to be unbecoming of his station, and were wary of how readily he could be persuaded by the tears and tales of the common folk.\\n\\nThese dissenting voices planted the seeds of discontent, which took root in the lawns and gardens of the nobles of Fenn, or as I have been instructed to say, the Grand City of Fenn.\\n':
        '<size=100%><line-height=110%>德西莱素有“人民之王”的美誉，因此当他决定把都城从与世隔绝的雷丁顿群山迁到众目睽睽之下的奥里斯、把城堡和宫廷抛在身后时，没有人感到意外。百姓们对这一决定欣喜若狂，整座城市张开双臂、大张旗鼓地迎接他们的国王。然而，并非所有人都这么容易被打动。有些人认为国王的举止有失身份，并对他如此轻易地被平民百姓的眼泪和故事所左右感到担忧。\\n\\n这些异议之声播下了不满的种子，在芬恩——或者按照别人吩咐我的说法，在芬恩大城——贵族们的草坪与花园中生根发芽。\\n\\n',
    # [DRAFTING STRATEGY VOL 3 P7]
    'DRAFT ROOMS YOU HAVE\\nNEVER SEEN BEFORE':
        '<size=100%><b>抽选你从未\\n见过的房间</b>',
    "•   In the KITCHEN, you can check which course is being\\n    served in the DINING ROOM that day. This will allow\\n    you the opportunity to draft specific rooms that will\\n    make the meal even more delicious!\\n\\n•  Besides counting as two bedrooms, BUNK ROOM also \\n   counts as two rooms! This will increase the amount of \\n   steps granted by MASTER BEDROOM, the amount    \\n   of gold spread by the TOMB and the amount of keys\\n   found in a SERVANT'S QUARTERS.\\n   \\n•  Each time you solve a puzzle in BILLIARD ROOM \\n   or PARLOR, the difficulty will increase slightly the\\n   next time you draft that room.\\n\\n•  Just because you didn't find any items in a room when\\n   you first explored it, doesn't mean that will be the case\\n   the next time you draft it.\\n":
        '<size=115%>•  在厨房里，你可以查看当天餐厅供应的是哪一道菜。这样你就有机会抽选特定的房间，让这顿饭变得更加美味！\\n\\n•  上下铺房除了算作两间卧室之外，也算作两个房间！这会增加主卧室提供的步数、墓室散布的金币数量，以及在仆人房里找到的钥匙数量。\\n\\n•  每当你解开台球室或会客厅里的一道谜题，下次抽选该房间时，难度都会略微提高。\\n\\n•  即使你第一次探索某个房间时没有找到任何物品，也不代表下次抽选它时还会如此。\\n',
    # [DRAFTING STRATEGY VOL 4 P3 & P6]
    'DICE are a resource that allow you to REROLL\\nfor new floorplans while drafting.':
        '<size=115%>骰子是一种资源，抽选时可用来重掷，\\n抽取新的平面图。',
    'For the endeavoring gardener, a <size=2.5><b>WATERING CAN</b> is a fundamental tool. But did you know, you can refill this item with   ? All you need to do is find a faucet with running water.':
        '<size=105%>对于勤奋的园丁来说，\\n<size=2.5><b>洒水壶</b></size>是一件不可或缺的\\n工具。但你知道吗，你可\\n以随时用<pos=20.2>给它重新灌满？\\n只需找到一个有自来水的水龙头就行。',
    # [DRAFTING STRATEGY VOL 5 P7 DEAD END CONTEST]
    'CAN YOU BEAT\\n<size=7>HIS RECORD?':
        '<align=justified><size=85%>你能打破\\n<size=5.5>他的纪录吗？',
    '<size=14><color=#000>END</color></size>\\nCONTEST':
        '<line-height=145%><size=11><color=#000>房间</color></size>\\n大赛',
    'On JANUARY 20TH, 1989, TARRO  MARTIZE SHOCKED THE WORLD OF ARCHITECTURE BY DRAFTING  NINETEEN DEAD ENDS IN ONE DAY.':
        '<size=95%>1989 年 1 月 20 日，塔罗·马蒂兹在一天之内抽选了十九个死路，震惊了建筑界。',
    # [A NEW CLUE 封面作者 + A NEW CLUE DRAFT 草稿手稿全部批注与误译]
    'MARION   MARIGOLD':
        '玛丽恩·玛丽戈尔德',
    '<size=6><b>ROUTE</b></size>\\ninstead?':
        '<line-height=140%><size=5><b>改用“路线”</b></size>\\n如何？',
    'DEAD\\nHERRINGS':
        '<line-height=145%>死胡同\\n烟雾弹',
    'He had retraced his sketches and studied the files,\\nRewritten his theories and gone through the piles\\nOf the evidence shown to god only known,\\nAnd retraced his steps, as it stretched on for miles.\\n':
        '<size=90%><line-height=14.72>他重新描摹草图，研读档案，\\n改写他的理论，翻遍一摞摞\\n只有天知晓的种种证据，\\n又重走他的足迹，那路途绵延数里。\\n',
    'CHECKED':
        '查遍了',
    'too much\\noverlap with clue\\nin the Secret Passage?':
        '<size=80%><line-height=152%>和密道里的线索\\n重叠\\n太多了？',
    'He looked and he looked under beds and in nooks,\\nhe questioned the maids, he questioned the cooks,\\nIt was already over, when he spoke to the chauffeur, \\nWho told him new clues were found only in books.\\n':
        '<size=80%><line-height=16.75>他看了又看，床底下和角落间里都找遍了，\\n他询问了女仆，又询问了厨师，\\n当他找司机问话时，一切早已尘埃落定，\\n司机告诉他，新线索只能在书里寻得。',
    'replace fork\\nwith something\\nconnected to\\n<size=14>  10':
        '<size=82%><line-height=158%>把叉子\\n换成与\\n<size=11>10</size> 有关的',
    'cuckoo two':
        '布谷鸟之二',
    '(unending homophones)':
        '<voffset=-1.5>（无尽的同音词）</voffset>',
    "From what I was told, I believe Margle's directory is\\ncurrently 22 rooms short of completion. No cause for concern yet\\nas Uncle has thankfully removed pump room from the draft pool.":
        '<line-height=180%>据我所知，玛格尔的名录\\n目前还差 22 个房间才完成。暂时还不必担心，\\n因为谢天谢地，叔叔已经把水泵室从抽选池中移除了。',
    'typed':
        '机打体',
    'TYPED':
        '机打体',
    'remove\\nsign\\nfrom\\nthis final\\nillustration':
        '<size=85%><line-height=145%>把标志从\\n最后这幅\\n插图里去掉',
    # [RED PRINCE DRAFT & BLUE PRINCE DRAFT]
    'The prince had a love,\\nFor everything red,\\n\\n':
        '<size=90%><line-height=12.88>王子心中有一份爱，\\n献给一切红色，\\n\\n',
    'He could not stand the sight,\\nOf a canary or a crow.\\nHe could not stand the white,\\nOf a swan in the snow.\\n':
        '<size=90%><line-height=14.9>他受不了看见\\n金丝雀或乌鸦的模样。\\n他受不了那片白，\\n雪中天鹅的白。\\n',
    '\\nWas not a <size=8>red hue!':
        '\\n<size=90%>并非<size=7.2>红色调！',
    'To my son Simon\\n<size=2> </size>\\n<size=8>IN WHOSE EYES I SEE THE\\nWORLD ANEW.\\n':
        '<size=72%>献给我的儿子西蒙\\n<size=2> </size>\\n<size=6.5><line-height=135%>在他的眼中，我重新\\n看见了世界。\\n',
    # [REDDINGTON GUIDE 封面（满足 T20 含 雷丁顿 & 观光指南，抬高避开红花纹）]
    '<size=6>SIGHTSEER S</size>\\nGUIDE':
        '<size=6.0><voffset=4.5>雷丁顿</voffset></size>\\n<size=7.8><voffset=5.4>观光指南</voffset></size>',
    # [DIARY - doc 脚步图标精准对齐 + 统一连接符 + 居中房间标题]
    'Observable Effects - I awoke the following\\nmorning with 10 less<size=.6>  </size> steps but also\\nobserved an additional star in the sky.':
        '<size=100%>观察到的效果 - 第二天早上醒来，\\n我少了整整 10<pos=15.0>步，但同时\\n也在夜空中多看到了一颗星星。',
    '<size=2>Effects -  About half the    the following day. </size>\\n<size=1> </size>\\nI also discovered a stray die had found its way into my pocket. Which was hardly shocking, given Hartleys history.':
        '<size=2>效果 - 次日约只剩一半<pos=20.8>。</size>\\n<size=1> </size>\\n我还发现一颗走失的骰子不知怎么跑进了我的口袋。考虑到哈特利的过往，这几乎不足为奇。',
    'Observable Effects - I awoke feeling very\\nrefreshed with more energy and more\\nthan normal.':
        '<size=100%>观察到的效果 - 我醒来时神清气爽，\\n精力更加充沛，连拥有的<pos=22.5>也\\n比平时更多。',
    'Servants Quarters':
        '<align=center>仆人房',
    'Master Bedroom':
        '<align=center>主卧室',
    # [Revane's Logbook Intro 消除 4 处批注重叠 + 对齐红划掉署名]
    'This is a record of my\\n   many indiscretions and':
        '<line-height=126%>这是一份记录，\\n   记下了我的诸多轻率之举和',
    'that would be\\n                   the day':
        '<line-height=182%>那可真是\\n                   破天荒了',
    'not many\\n              apparently':
        '<line-height=170%>看来\\n              并不多',
    'As the groundskeeper of a vast estate, it is my responsibility to ensure the property remains well-maintained and beautiful all year round. From the many green rooms of the manor to the sprawling lawns, it is my duty to attend to every aspect of the grounds, ensuring they are orderly, presentable and accessible so that they may be appreciated by both guests and the family.\\n\\n\\nThis logbook, many years overdue, will serve as a record of some of my duties, discoveries and contributions I have made to the estate over the many years I have served here as groundskeeper and however many more are\\nyet to come.\\n\\n\\n                                     -Denny Revane\\n':
        '<size=100%><line-height=110%>作为一座广阔庄园的园丁，我有责任确保这片地产一年四季都维护良好、美丽宜人。从宅邸里众多的绿色房间到绵延的草坪，我有义务照料庭院区的方方面面，确保它们井然有序、体面整洁、便于通行，让宾客和家人都能欣赏。\\n\\n\\n\\n\\n\\n\\n这本拖延多年的日志，将记录我在此担任园丁的这许多年里——以及往后不知还有多少年——为庄园所履行的部分职责、所做的发现和贡献。\\n\\n\\n\\n\\n<pos=25.0>——丹尼·雷瓦恩\\n',
    # [MT HOLLY SCRAPBOOK 小玩意儿框（满足 T20 含 <line-height=）]
    "Contraptions\\n  I've made":
        '<size=68%><line-height=145%>我造的\\n  小玩意儿',
    # [DARE LETTER 信封避开蓝色「挑战」]
    'open only if you':
        '唯有敢于接受',
    # [LAB LETTER 4 草图房间框 + LAB LETTER 11 员工表行距与换行]
    'BOILER\\nROOM':
        '<size=85%>锅炉房',
    'PUMP\\nROOM':
        '<size=85%>水泵室',
    'LAUNDRY\\nROOM':
        '<size=85%>洗衣房',
    '<b>MRS. ANNE BABBAGE</b> - House Manager, My Boss\\n<b>KIRK DARREN</b> - Head of Security\\n<b>RANDOLPH MOORE</b> - Lead Lab Technician, Network Admin,   \\n                     Humble author of these letters\\n<b>KIMBERLY THOMPSON</b> - Lab Assistant and helpful sidekick\\n<b>CHEF DeCAMP</b> - Head of Kitchen, maker of tasty meals\\n<b>HARTLEY RUOTA</b> - The Baron’s Personal Valet (retiring)\\n<b>CHRISTOPH</b> - The Chauffeur\\n<b>ROBERT NOGULA</b> - The New Groundskeeper\\n\\n':
        '<size=95%><b>安妮·巴贝奇太太</b> - 宅邸总管，我的上司\\n<b>柯克·达伦</b> - 安保主管\\n<b>伦道夫·摩尔</b> - 首席实验室技术员、网络管理员、\\n                     这些信件的拙笔执笔人\\n<b>金伯莉·汤普森</b> - 实验室助理兼得力助手\\n<b>德坎普主厨</b> - 厨房主管，美味佳肴的缔造者\\n<b>哈特利·鲁奥塔</b> - 男爵的私人贴身男仆（即将退休）\\n<b>克里斯托夫</b> - 司机\\n<b>罗伯特·诺古拉</b> - 新来的园丁\\n\\n',
    # [REPELLENT & ALLOWANCE 管家职称精准落位于安妮·巴贝奇签名下方]
    'Master Simon,\\n   Imagine my surprise upon arriving at the estate this morning, only to discover a SECOND FOUNDATION so casually situated among the trees and chirping crickets of the West Grounds! Now, I have never professed to be a skilled draftsman, and maybe this is not as unintended a mistake as it appears.  There is a chance that this redundant room is part of some greater strategy I cannot fathom. Or, perhaps more likely, morbid curiosity simply got the better of you.\\n\\nHowever, should that curiosity wane and you come to regret your recent decision, this can of REPELLENT will certainly prove useful.\\n\\n                                   House Manager':
        '<size=100%><line-height=108%>西蒙少爷：\\n   今天早上我来到庄园，竟发现西庭院区的树丛和鸣虫之间随随便便地多出了第二座地基，您可以想象我有多惊讶！我从不自诩是什么高明的绘图员，也许这并不像看上去那样是个无心之失。这个多余的房间有可能是某种我无法参透的宏大策略的一部分。又或者，更有可能的是，您只是被病态的好奇心冲昏了头。\\n\\n不过，倘若那份好奇心消退，您开始后悔最近的决定，这罐驱除剂必定会派上用场。\\n\\n\\n\\n\\n\\n<pos=46.9>宅邸管家',
    'Master Simon,\\n      Good morning. It has come to my attention that you have been granted a daily allowance to use while on the estate. If it is convenient for you, I will leave the required sum here in the Entrance Hall each morning.\\n       If there is anything else you require, please do\\nnot hesitate to ask. Even though we have all been requested to remove ourselves from the premises during your stay, I can assure you I am still personally overseeing that the estate is at least operating at a baseline standard of service that I hope you will one day come to expect of us.\\n\\n\\n                                       House Manager':
        '<size=100%>西蒙少爷：\\n      早上好。我得知您在庄园期间获准每天领取一笔零用钱。如果您方便的话，我每天早上都会把这笔钱放在门厅这里。\\n       如果您还需要别的什么，请尽管开口。虽然在您逗留期间，我们所有人都被要求离开庄园，但我可以向您保证，我仍在亲自监督，确保庄园至少维持在基本的服务水准——我希望有一天，您会将这样的水准视为我们理所应当提供的。\\n\\n\\n\\n\\n\\n\\n\\n<pos=54.48>管家',
    # [THE WILL P2/P3/P5 & THE WILL B P1/P2/P4 对齐 ——◇—— 分隔花纹 + P3 防剧透黑块涂黑 + 统一琳娜]
    'Thirdly, to my faithful valet, <size=5>Hartley Ruota</size>, I hereby gift to him the lake house in Trinsdale as a small measure of gratitude for his many years of unwavering loyalty and devoted service. I direct that my executor take such steps as are necessary to  transfer ownership of the said lakehouse to Hartley Ruota and should use all reasonable efforts to persuade him to accept the same.\\n\\n\\nFurthermore, to my late cousin Tillynn’s two children, <size=5>Courtney Ferrine</size> and <size=5>Rygard Ferrine</size>, who have sometimes been impulsive and hasty in their actions, I grant to each a cuckoo clock set eternally on the sacred hour, for only time will tell when they are ready to slow down enough to appreciate the gifts bestowed upon them with the patience and wisdom that comes with maturity.\\n\\n\\nIn the case that <size=5>Lionel Epsen</size> should return from his travels abroad, or in the event that any of his heirs should present themselves, I bequeath to him or them, as the case may be, the diary and its related key, which formerly belonged to his sister, Clara Epsen, which I have kept in her room and beside her grave, respectively (and respectfully).\\n':
        '<size=100%>其三，予本人忠心耿耿之贴身男仆<size=5>哈特利·鲁奥塔</size>，本人特将特林斯代尔之湖畔别墅相赠，以聊表对其多年来矢志不渝的忠诚与尽心侍奉的些许谢意。本人指示遗嘱执行人采取一切必要步骤，将上述湖畔别墅之所有权过户予哈特利·鲁奥塔，并应尽一切合理努力劝说其接受此赠与。\\n\\n\\n\\n\\n此外，予本人已故表亲蒂琳之二位子女——<size=5>考特尼·费林</size>与<size=5>里加德·费林</size>，鉴于二人行事时有冲动急躁之举，本人谨各赐布谷鸟钟一座，指针永恒定格于神圣时刻；盖唯有时间方能证明，二人何时能放缓脚步，以成熟所带来的耐心与智慧，珍视世间所赐之礼。\\n\\n\\n\\n\\n\\n倘若<size=5>莱昂内尔·埃普森</size>日后自海外游历归来，或其名下任何继承人现身相认，本人谨视情形将原本属于其妹克拉拉·埃普森之日记本及相应钥匙遗赠予彼等；此二物现由本人分别（且怀着敬意）妥善安放于其生前卧室与墓碑之侧。\\n',
    'In addition, it is my fervent desire that the GALLERY, along with all the artwork contained within be bestowed upon the <size=5>Reddington Museum of Art</size>, including the sculptures, exhibits and the entire collection of drawings by Christopher Manson, comprised of four pieces entitled Think, Ponder, Realize, and Ruminate<size=1> </size>. This generous donation shall be made one year hence, following the date of my earthly departure <i>(when it will be removed from Mount Holly’s draft pool.)</i>\\n\\n\\n\\nMoreover, to the <size=5>Grand Cathedral of Eraja</size>, I bequeath eight stone statues, sculpted in the likeness of the eight Ajeran Angels: Orinda, Lydia, Rynna, Joya, Dauja, Veia, Mila, and Draxus. These sculpted figures have been in the Sinclair tomb for multiple generations, and, even though there has been much debate over their natural numeric order, they have nevertheless remained steadfast in their safeguarding of our family’s secrets. \\nI trust they will continue to provide the Cathedral of Eraja \\nthat same level of stewardship.\\n':
        '<size=100%>此外，本人殷切期盼将画廊连同其内所藏全部艺术品一并捐赠予<size=5>雷丁顿艺术博物馆</size>，其中包括所有雕塑、展品以及克里斯托弗·曼森的全套画作——该系列共含四幅作品，题为《T<mark=#000000FF><color=#000000>hink</color></mark>》、《P<mark=#000000FF><color=#000000>onder</color></mark>》、《R<mark=#000000FF><color=#000000>ealize</color></mark>》与《R<mark=#000000FF><color=#000000>uminate</color></mark>》。此项慷慨捐赠将于本人辞世满一年后生效<i>（届时该房间亦将自霍利山的抽选池中移除。）</i>\\n\\n\\n\\n\\n\\n\\n再者，予<size=5>埃拉扬大教堂</size>，本人谨遗赠八尊石像，其皆依八位阿杰拉天使之形貌雕琢而成，依次为：奥林达、莉迪亚、琳娜、乔娅、道娅、维娅、米拉与德拉克苏斯。此八尊石像已在辛克莱家族墓室中矗立数代，纵然世人对其自然次序多有争论，它们仍始终坚定如一地守护着本族之秘。\\n本人深信，它们今后亦将为埃拉扬大教堂尽到同样忠实的守护之责。\\n',
    'As one final gift to my grand-nephew, Simon P. Jones, regardless of whether he finds ROOM 46 or not, I leave and bequeath to him the original manuscripts of his mother’s works that were produced here, under the roof of her childhood home. These preliminary draft copies include <i>RED PRINCE</i> which she wrote while visiting the estate during the brightest of her days, and <i>A NEW CLUE</i> which she penned here during the darkest.\\n\\nI hope that in due time and in <b>the natural order of things</b>, you will come to be content, as I have, with what little of herself she left us.\\n\\n\\n\\n\\nIN WITNESS WHEREOF, I have hereunto set my hand this 18th day of March, Nineteen Hundred and Ninety-three, ':
        '<size=100%>作为留给我侄孙西蒙·P·琼斯的最后一份礼物，无论他是否找到 46号房，我都将他母亲在此地、在她童年故居的屋檐下创作的作品原稿遗赠给他。这些初稿包括她在一生中最光明的日子里来庄园小住时写下的<i>《红王子》</i>，以及她在最黑暗的日子里于此执笔的<i>《新线索》</i>。\\n\\n我希望，假以时日，在<b>万物的自然秩序</b>之中，你会像我一样，对她留给我们的那一点点她自己感到满足。\\n\\n\\n\\n\\n\\n\\n\\n\\n特此为证，本人于一九九三年三月十八日亲笔签署，',
    "I, Auravei of Mount Holly, architect, mother, and reluctant baroness, being weak of body but of perfect mind and memory, thanks be to Orinda, do make and ordain this document my last will and testament;  As I commit my final wishes to paper, may it be done so in the tapestry and color of my life's work. May it be written under the tree of creativity and in the shade of truth that has sheltered my loved ones from the villainy of country and countrymen. In that same spirit of defiance, I hereby revoke all wills and codicils heretofore printed on common hueless parchment.\\n\\nI, first, being somewhat religious, give my soul to Rynna, my ashes to Veia, and my remainder to man - as will be detailed in the pages and clauses that follow this foolishly superstitious passage.\\n\\n":
        '<size=100%>本人，霍利山的奥拉薇，建筑师、母亲、不情愿的男爵夫人，虽身体虚弱，但心智健全、记忆清晰，感谢奥林达，特立此文件为我的最后遗嘱。既然我要将最后的心愿付诸纸上，就愿它以我毕生作品的织锦与色彩写成。愿它在创造之树下、在真理的荫庇中写成——正是这荫庇，护佑我所爱之人免遭国家与同胞的恶行。本着同样的反抗精神，我特此撤销此前印于普通无色羊皮纸上的一切遗嘱及遗嘱附录。\\n\\n\\n\\n\\n首先，我多少有些宗教信仰，因此将我的灵魂交予琳娜，将我的骨灰交予维娅，将我其余的一切交予世人——具体如这段愚蠢迷信的文字之后的各页与各条款所述。\\n\\n',
    'In the second order, should my husband, Baron Tomas Sinclair, survive me, I grant to him his choice of sentimental keepsake he may wish to retain in remembrance of me. As our union was never founded on material dependency, I make no provision for his future, nor for my eldest son, Herbert S. Sinclair, as he will, in due course, inherit his father’s titles, enterprises and fortune. However, the estate of Mount Holly, its many floorplans, and storied secrets, are mine and mine alone to grant, and I have neither pledged nor suggested it will be granted to either of my children. (Further details concerning its disposition to follow.)\\n\\n\\n\\nI do, in the third order, bestow upon my youngest son, Simon, my library, including its books, manuscripts, and musings. For I have long believed that Simon, much like myself, finds greater delight in the realm of imagination than in the mundane realities of everyday life. I hope he cherishes these books, for within their pages lie doorways to endless worlds of wonder and knowledge.':
        '<size=100%>其次，若吾夫托马斯·辛克莱男爵尚存于世，本人准许其自选一件寄托情思的纪念品以作缅怀。鉴于我二人之结合从未建立于物质依附之上，本人不再为其日后生活另作安排，亦不惠及长子赫伯特·S·辛克莱——他终将顺理成章承袭其父之爵位、产业与家财。然而，霍利山庄及其诸多平面图与尘封秘辛，唯本人独享处置之权，本人从未向任一子女许诺或暗示过将其相授。（有关庄园归属之详规详见后文。）\\n\\n\\n\\n\\n\\n\\n\\n\\n第三，本人谨将私人图书馆——连同其间全部藏书、手稿与随笔——遗赠予幼子西蒙。我向来深信，西蒙与我一样，在想象的天地中所获之欢愉远胜于尘世日常的平庸琐碎。愿他珍爱这些书籍，因为书页之间，正藏着通往无尽奇境与智慧世界的门扉。',
    'The estate, being of generous size, is more than capable of accommodating multiple parties without inconvenience. It is with the understanding, however, that preparations for eventual relocation should be made, as such leniency will not be afforded to subsequent generations\\n\\n\\nI do hereby constitute and appoint my colleague and fellow practitioner of architecture, Quarteress Alicias Erin of Trinsdale, the exclusive charge and office of executrix of this instrument. If ever the forty-sixth room of my Mount Holly is discovered and <i>The Blue Testament of Auravei</i> be delivered unto her hands, or unto any of her descendants,  I do ordain that they shall bear sole dominion and discretion to override and render null any and all prior arrangements heretofore made in my stead or in the name of my seed. I trust in her, and in the generations that follow her, to fulfill this role faithfully, in steadfast adherence to the wishes laid out in the foregoing pages of this document.\\n<size=3>\\n\\n</size>\\n':
        '<size=100%>庄园幅员辽阔，足可同时容纳多方居住而不致彼此不便。然须明悉，各方仍应及早筹谋日后迁居之事，因后世子孙将不再享有此等宽容。\\n\\n\\n\\n\\n本人特此委任同僚暨建筑界同仁——特林斯代尔的艾丽西亚斯·艾琳女士——为本遗嘱之唯一执行人。若他日吾之霍利山庄第 46 号房间终被发现，且<i>《奥拉薇的蓝色遗嘱》</i>得以交至她或其任一后裔手中，本人特此敕令：彼等将享有唯一全权与裁量权，得以推翻并废止此前以本人或本人血脉名义所立之一切安排。本人深信她及后世子孙定将忠实履职，恪守前页所载之一切遗愿。\\n<size=3>\\n\\n</size>\\n',
    # [THE DEED - DOC 正文对齐「四至疆界」「契约条款」+ 封面签名防超框 + 抬离下划线与编号]
    '<i>that</i> <b><size=2.8>LORD ARTHUR CLEMENTINE</size></b>, rightful owner of the land that rests in the northern range of the Reddington Mountains, doth grant and convey to the bearer of this document, <b><size=2.8>LADY AURAVEI OF TRINSDALE</b></size>, the land, forest, and waters of the sheer cliffs that rest in the northern shadow of the <b><i>"holly leaf mountain"</i></b>, with all the rights, privileges, and appurtenances thereunto belonging.\\n\\n\\nThe property of <b>MOUNT HOLLY</b>, consists of dense woods, flanked by cliff walls, irrigated by mountain spring streams and punctuated by several runoff waterfalls. This area is sheltered between the summit’s northern slope and saddle, spanning across <size=3><b>80</size> <size=2.>ODD ACRES</b></size> of land. The property is situated south-west of Reddington, bounded on the south by steep crags, and abutting the east by the high-road to Tanner Fork.\\n\\n\\nI, <size=2.7> LORD ARTHUR CLEMENTINE</size>, covenant, promise and agree with <size=2.3>LADY AURAVEI</size>, her heirs and assigns, that I am lawfully seized and possessed of the said premises, that the same are free and clear of all encumbrances, that I have good right to sell and convey the same to the said Lady Auravei, her heirs and assigns, and that I will warrant and defend the same against all lawful claims and demands whatsoever.\\n\\n\\n':
        '<size=100%><i>兹证明</i>，雷丁顿山脉北麓土地之合法所有者<b><size=2.8>亚瑟·克莱门汀勋爵</size></b>，谨将坐落于<b><i>“冬青叶山”</i></b>北阴陡崖之土地、林木与水域连同其一切权利、特权及附属权益，悉数授予并转让予本契约持有人<b><size=2.8>特林斯代尔的奥拉薇夫人</size></b>。\\n\\n\\n\\n\\n\\n<b>霍利山庄</b>地产涵盖茂密林地，两侧峭壁环绕，山泉溪流纵横，间有数道飞瀑倾泻。此地隐蔽于主峰北坡与山鞍之间，占地约<size=3><b>80</size> <size=2.>余英亩</b></size>，地处雷丁顿西南，南临陡峭岩壁，东接通往坦纳岔口之大道。\\n\\n\\n\\n\\n\\n\\n本人<size=2.7>亚瑟·克莱门汀勋爵</size>谨向<size=2.3>奥拉薇夫人</size>及其继承人与受让人立约保证：本人依法持有上述地产，该地产无任何债务负担，本人享有完全合法之出让权，并将就一切合法申索与要求予以担保维护。\\n\\n',
    '<size=3.5>d</size> A<size=3.5>rthur</size> C<size=3.5>lementine':
        '<size=3.2>亚瑟·克莱门汀勋爵',
    'L<size=3.5>ord</size> A<size=3.5>rthur</size> C<size=3.5>lementine':
        '<size=3.2>亚瑟·克莱门汀勋爵',
    'DEED':
        '<align=center>地契',
    'Lady Auravei of Trinsdale':
        '<voffset=0.5>特林斯代尔的奥拉薇夫人</voffset>',
    'satisfied of record':
        '<voffset=1.0>记录无误</voffset>',
    'ANEW FINCLARK, STATIONERS, REDDINGTON, FENN ARIES':
        '<size=130%>阿纽·芬克拉克文具店，雷丁顿，芬恩艾瑞斯',
    # [garage Note, locker note, MONK NOTE PIECE, STUDY NOTE, ballroom photo, BIRTH CERTIFICATE]
    "Christoph, this is the third time this\\nmonth you and the car have been gone\\nwhen your services were required. I\\ndon't care how long you have been\\ndriving for his lordship, your absences must be accounted for.\\n\\t\\t":
        '<line-height=155%>克里斯托夫，这个月已经是第三次\\n需要你出车的时候你和车都不见踪影了。\\n我不管你给勋爵大人开了多少年车，\\n你的缺勤必须有个交代。\\n\\t\\t',
    "\\n\\n\\n\\n<b> possible locations</b>\\n • North of the Antechamber\\n• Below the Foundation \\n • Full House of 45 Rooms + Bunk Room?\\n • Secret door in Tomb \\n • Doesn't exist (Red Herring)":
        '\\n\\n\\n\\n<size=100%><line-height=175%><b> 可能的位置</b>\\n • 前厅以北\\n• 地基下方 \\n • 45 个房间全满 + 上下铺房？\\n • 墓室里的暗门 \\n • 不存在（障眼法）',
    '<size=6>the rumored</size> <size=11>Room 46</size>\\n':
        '<line-height=182%><size=6>传闻中的</size><pos=52.0><size=11>房间</size><pos=72.1><size=11>46</size>\\n',
    'GROTTO!!!!':
        '岩洞！！！',
    ' S       s the s\\n  DEADLY IS THE<size=1.1> </size>S\\n <size=3.2> </size>HEAVY is the cr\\n <size=3.6> </size>READY IS THE TH':
        ' 稳<pos=32.5>握……\\n  致命的是那……\\n <size=3.2> </size>沉重的是那王……\\n <size=3.6> </size>就绪的是那王……',
    "I don't know if it's possible with so little time left, but I need to remember to ask Anne if we can commission new artwork for <b>ALL</b> the rooms of the house.\\n\\n":
        '<size=105%>我不知道剩下的时间这么少\\n还来不来得及，但我得记着\\n问问安妮，能不能为宅邸里\\n委托创作新的画作，覆盖<b>所有</b>\\n房间使用。\\n\\n',
    "\\n\\nWe need them produced in sets of two (a pair for each room). Honestly, I have no idea what I'm thinking.  I'm likely delusional to think this can be pulled off by Thursday.":
        '\\n\\n<size=105%>我们需要它们成对制作（每个房间一对）。说实话，我也不知道自己在想什么。觉得能在周四前搞定，我大概是疯了。',
    'Clara &\\n           Simon\\n\\n<size=1.2>            Inneclipse   Ball   1952</size>':
        '<line-height=148%>克拉拉与\\n           西蒙\\n\\n<size=1.2>            因内克利普斯舞会 1952</size>',
    'This document attests <i>that </i> __________________________\\n<i>was born to </i> ____________________________________\\n<i>in this Hospital at </i> _______________________________\\n<i>the ________ day of __________ in the Sixth Era, _____':
        '<i>兹证明 </i> __________________________\\n<i>父母为 </i> ____________________________________\\n<i>于本医院 </i> _______________________________\\n<i>第六纪元 _________ 年 ______ 月 ______ 日出生',
    # [castle 1..8 石碑铭文放大排版（庄重 4~5 行，消除瘦长竖条）]
    'In\\nAries\\ncourt\\nwhere\\nthe\\nking\\nnow\\nlays':
        '<size=135%><line-height=128%>在艾瑞斯\\n宫廷之中\\n国王如今\\n长眠之处',
    'on\\nthe\\nsacred\\nhour\\nthat\\ntimeworn\\nphrase':
        '<size=135%><line-height=128%>于神圣\\n时辰之际\\n那句古老\\n沧桑箴言',
    'will\\na\\nyouth\\napproach\\nwith\\nempty\\narms':
        '<size=135%><line-height=128%>将有少年\\n赤手空拳\\n孤身一人\\n缓步走来',
    'WITHOUT\\nGIFTS\\nNOR\\nGOLD\\nNOR\\nMANNERED\\nCHARMS':
        '<size=135%><line-height=128%>无须礼赠\\n亦无黄金\\n更无矫饰\\n浮华仪容',
    'AND\\nIN\\nSKY\\nABOVE\\nA\\nBRILLIANT\\nSIGN':
        '<size=135%><line-height=128%>且看苍穹\\n高空之上\\n一道璀璨\\n耀眼星兆',
    'A\\nSULLEN\\nCROSS\\nAS\\nFIVE\\nSTARS\\nALIGN':
        '<size=135%><line-height=128%>五星连珠\\n齐聚之际\\n阴郁十字\\n赫然显现',
    'A\\nPATIENT\\nFIGURE\\nA\\nRECKONING\\nGREAT':
        '<size=135%><line-height=128%>一位隐忍\\n守候身影\\n一场宏大\\n宿命清算',
    'THE\\nBLACK\\nKEY\\nIS\\nLYING\\nWITH\\nTHE\\nLAST\\nKING\\noF\\nEIGHT':
        '<size=135%><line-height=128%>黑色钥匙\\n此刻正静\\n躺于八之\\n末代国王\\n身旁',
    # [室外温度计 HUD: Grounds 现由 v8_fixes.apply_v19_terminology 统一译为「户外区」]
}

# 需要新增进翻译表（原本表中不存在）的独立安全键
V14_NEW_KEYS = {
    'IF': '如果',
}

# 跨页句子连贯性（信雅达）片段替换：仅在对应文档的精确句子上生效
V14_CROSSPAGE_POLISH = [
    # 《黑桥的诅咒》P8 左→右：「最凶恶的 | 对强盗的恐惧」误译+断裂修复
    ('他曾多次在最凶恶的\\n', '他曾无数次亲眼见过，哪怕是最凶神恶煞的\\n'),
    ('对强盗的恐惧，一见到一篮浆果便化为乌有。', '强盗，只要递上一篮浆果，脸上那股凶相便会瞬间烟消云散。'),
    # 《黑桥的诅咒》P15 左→右：「可怕的 | 穷困潦倒」生硬修复
    ('他亲眼见识过那些可怕的', '他曾亲眼见识过赤贫的'),
    ('穷困潦倒，杰斯珀发现自己的心也同样不愿让手松开。', '残酷与绝望，杰斯珀发觉，自己的心同样不肯让手松开。'),
    # 《黑桥的诅咒》P18 左→右：倒装生硬修复
    ('这里<size=2.69>没有多少回旋的余地，在这 ', '这里<size=2.69>实在没什么腾挪的余地，在这座'),
    ('树哨，这是为了满足哨所所需的隐蔽而不得不做的让步。', '树梢哨位里，狭窄正是为了藏身所必须付出的代价。'),
    # 《黑桥的诅咒》P19 左→右：「这项任务 | 以确保」缺谓语修复
    ('白天，这项任务', '白天，她们的任务便是'),
    ('以确保旅人路过时不会停留。', '确保过路旅人径直通过、绝不停留。'),
    # 《黑桥的诅咒》P20 右→P21 左：「从来没有 | 曾经见过」病句重复修复
    ('五年里，她从来没有', '五年里，她还从未'),
    ('曾经见过在黑卫队就在附近时，光天化日之下劫走一辆马车。', '见过有人敢在黑卫队就在附近时，光天化日之下劫走一辆马车。'),
    # 《黑桥的诅咒》P22 左→右：「飞快地扫了一眼 | 回头张望」语义重复修复
    ('米勒此刻完全糊涂了，她飞快地扫了一眼', '米勒一时摸不着头脑，连忙回身'),
    ('回头张望，看是否也有马匹从后方逼近。', '朝身后望去，看是否也有马匹从后方逼近。'),
    # v15 《客厅红信》P2→P3：「建立起来的家园， | 一个房间接一个房间。」英式倒装修复
    ('我太眷恋我们家族一手建立起来的家园，', '我太眷恋这座由我们家族一砖一瓦、'),
    ('一个房间接一个房间。是的，我有强烈的预感', '一间间屋子亲手筑起的家园。是的，我有强烈的预感'),
    # v15 《实验室信件 5》P2→P1：「愿意想象 | 我们是朋友」生硬修复
    ('而且跟他共事了六年，我至少愿意想象', '而且和他并肩共事了六年，我至少愿意相信'),
    ('我们是朋友，而且我很了解他。', '我们称得上是朋友，我也算真正了解他。'),
    # v15 《地下红信》去除句中多余三空格 + 统一「沃斯·劳德」拼写 + 修复 P4 病句逗号
    ('加入那些   没完', '加入那些没完'),
    ('沃思·劳德先生', '沃斯·劳德先生'),
    ('我热切地，期待', '我热切期待'),
    # v15 《书房红信》P2 统一房间名「闭馆展厅」（原 P1 闭馆展厅 / P2 非公开展厅 矛盾）
    ('“非公开展厅”的红图', '“闭馆展厅”的红图'),
    # v15 《闺房红信》统一亲属称谓「侄女」+ 信雅达润色
    ('如此不把你的外甥女放在心上', '如此不把你的侄女放在心上'),
    ('如果你以沉默为这场背叛祝福，那么我们的儿子、你的继承人西蒙，将会继承一笔由谎言堆砌的财富，当他得知你那该死的愚蠢时，他会唾弃你的坟墓。',
     '如果你以沉默纵容这场背叛，那么我们的儿子、你的继承人西蒙，将会继承一笔由谎言堆砌的财富；当他看清你这该死的愚行时，他定会唾弃你的坟墓。'),
    # v15 《防空洞红信》P3 统一敬称「您」+ 意象润色
    ('渴望一个你不是恶人的故事。', '渴望一个您不是恶人的故事。'),
    ('不满的窗户和百叶窗被一把推开。', '沉闷压抑的窗扉与百叶窗被一把推开。'),
    # v15 《驱除剂信件》统一敬称「您」（原前段「您」后段跳「你」）
    ('不过，倘若那份好奇心消退，你开始后悔最近的决定', '不过，倘若那份好奇心消退，您开始后悔最近的决定'),
    # v15 《实验室信件》系列去除句中英文硬换行 + 术语/信雅达润色
    ('不过你\\n父亲提到过你对电脑很感兴趣，所以我有种感觉，你可能会比\\n你的叔公更喜欢亲自动手。',
     '不过你父亲提到过你对电脑很感兴趣，所以我有种感觉，你可能会比你的叔公更喜欢亲自动手。'),
    ('我终于和\\n亲自设计这套系统的技术员通上了话，\\n并整理了一份实用的操作说明清单。',
     '我终于和亲自设计这套系统的技术员通上了话，并整理了一份实用的操作说明清单。'),
    ('非得用锅炉才能到达\\n46号房', '非得用锅炉才能到达46号房'),
    ('才能获准访问\\n<b>黑桥</b>。', '才能获准访问<b>黑桥</b>。'),
    ('这些信件的谦卑作者', '这些信件的拙笔执笔人'),
    ('保险箱  密码\\n     D8', '保险箱密码\\n     D8'),
    # v15 《继承信/冰柜信/墓穴信》去除句中硬换行 + 信雅达润色
    ('当你读到这封信时，我想你\\n已经完全了解我的遗愿', '当你读到这封信时，我想你已经完全了解我的遗愿'),
    ('他们只是把钥匙交给我，事情就这样了结了。', '他们只是把钥匙交给我，便再无下文。'),
    ('如果这阴暗的墓穴能以这般阴森的例子给你留下哪怕一丝印象；', '如果这座阴暗的墓穴能以这般森然的前车之鉴，在你心中留下哪怕一丝触动；'),
    # v15 《课堂信件》与《鸽子信件》机翻腔润色
    ('被 C.B.E. 的政治心血来潮所阻挠，真是可惜。', '被 C.B.E. 一时的政治好恶所阻挠，真是可惜。'),
    ('我的鸟群里每一只都找到回家的路是非常不可能的。', '我的鸟群里每一只都能顺利找到回家的路，这几乎是不可能的。'),
    # v16 全量图书/绘本/剪报/指南跨页断句与重大误译修复（信雅达）：
    # 1. 《新线索》P5：「是谁告诉他」(定语从句 Who 误译为疑问词!) + P11 去重复「真的会是真的吗」
    ('当他找司机问话时，一切都已经结束了， \\n是谁告诉他，新线索只能在书里找到。',
     '当他找司机问话时，一切早已尘埃落定，\\n司机告诉他，新线索只能在书里寻得。'),
    ('你终于找到它了吗？这真的会是真的吗？', '你终于找到它了吗？这会是真的吗？'),
    # 2. 《游泳的鸟》P4 左→右：「并不怎么坦诚 | 敬这样一个念头」(not very open to the idea 严重割裂误译!)
    ('然而我的朋友们\\n<pos=12.64><size=3.7>并不怎么坦诚', '然而我的朋友们\\n<pos=12.64><size=3.7>并不怎么接受'),
    ('敬这样一个念头：比起海洋，\\n<pos=7.65>我没那么爱天空。', '这样一个念头：比起大海，\\n<pos=7.65>我没那么爱天空。'),
    # 3. 《奥林迪亚史》（普通版+初版）P5 与 P7/8 跨页重复动词与倒装修复
    ('而第三纪元的标志，便是修建', '而第三纪元的标志，便是修建了'),
    ('铺开了一张庞大的\\n铁路网', '一张庞大的\\n铁路网'),
    ('眼看内战已无可避免，王国的各军团被紧急召回，从', '眼看内战已无可避免，王国的各军团火速撤离'),
    ('边境，以镇压并终结“芬恩起义”。', '边境，奉命镇压并平息“芬恩起义”。'),
    # 4. 《档案室剪报 1》P3：「但尚未认定 | 以防有人蓄意作案」(have not deemed the | case foul play 严重误译!) + P0 去双空格
    ('家人和当地警方都非常担忧，但尚未认定', '家人和当地警方都非常担忧，但尚未将此案定性为'),
    ('以防有人蓄意作案。', '蓄意谋害。'),
    ('她的绘本《游泳的鸟》  被选为', '她的绘本《游泳的鸟》被选为'),
    # 5. 《晨报》P1 跨栏主语缺失修复
    ('尤其是他撰写了十余年的热门专栏“男爵难题”。关于', '尤其是他撰写了十余年的热门专栏“男爵难题”。而昨天关于'),
    ('他昨天宣布继承人一事，给忠实的追随者们留下了最后一个值得玩味的谜团。',
     '他指定继承人一事的细节，也给忠实的追随者们留下了最后一个值得玩味的谜团。'),
    # 6. 《抽选策略 Vol.1》P2(暴露于|显露出来)、P4(这种颜色的|可能)、P6(边框颜色是|金币) 跨栏误译修复
    ('用于制作平面图的化学药剂会使涂层纸在暴露于', '用于制作平面图的化学药剂会使涂层纸变黑，一旦暴露于'),
    ('显露出来。这种乌黑的色调', '光线之下。这种乌黑的色调'),
    ('往往需要尽可能多地抽选这种颜色的', '往往需要抽选这种颜色的房间，越多越'),
    ('可能。你在宅邸中抽选的绿色房间越多', '好。你在宅邸中抽选的绿色房间越多'),
    ('金币，增强购物体验中的奢华与精致感。', '金色，更添购物体验中的奢华与精致感。'),
    # 7. 《抽选策略 Vol.2》P5(日后将会带来|日后的红利)、P6(房间中，|宅邸中。) 跨栏重复修复
    ('提供了许多  策略，日后将会带来', '提供了许多策略，将来定会带来'),
    ('日后的红利。', '丰厚的红利。'),
    ('只会被放置在当前启用的房间中，', '只会被放置在当前已抽出的'),
    ('宅邸中。散布的物品数量', '宅邸房间中。散布的物品数量'),
    # 8. 《抽选策略 Vol.3》P6 倒装修复 + P8 去句中硬换行
    ('这些房间单独来看并不强，但可能变得非常有用', '这些房间单独来看并不起眼，可一旦你发现'),
    ('当它们之间的联系最终被发现时。', '它们之间的联动，便会变得极为实用。'),
    ('虽然我们在本期中为读者提供了\\n许多可以尝试的策略和技巧', '虽然我们在本期中为读者提供了许多可以尝试的策略和技巧'),
    # 9. 《抽选策略 Vol.4》P2 跨栏语序倒错修复 + P5/6 去 6 空格
    ('选择合适的工具来完善你的抽选至关重要', '挑选称手的工具来辅助你的抽选'),
    ('技巧。在本期 《抽选策略》中', '技巧就显得尤为重要。在本期《抽选策略》中'),
    ('多元的      建筑设计天地', '多元的建筑设计天地'),
    # 10. 《抽选策略 Vol.5》P5 重复动词(规划|制定) + P6 语态顺畅
    ('这让建筑师能够规划', '这让建筑师能够更加精准、'),
    ('更精准、更有目的地制定策略。', '更有针对性地规划整日策略。'),
    ('赐予献上金币的虔诚访客。', '会被赐予献上金币的虔诚访客。'),
    # 11. 日志、遗嘱、明信片与便条去句中硬换行 + 统一书名
    ('不再假装在乎\\n我的工作', '不再假装在乎我的工作'),
    ('不过谁也说不准那只\\n猫什么时候想出去透透气。', '不过谁也说不准那只猫什么时候想出去透透气。'),
    ('如果您还需要别的什么，请\\n尽管开口。', '如果您还需要别的什么，请尽管开口。'),
    ('这最后一张明信片，其实是我坐在\\n 家中书桌前写的。', '这最后一张明信片，其实是我坐在家中书桌前写的。'),
    ('尽管这里的天气\\n比莫拉杰要恶劣得多。', '尽管这里的天气比莫拉杰要恶劣得多。'),
    ('它们今后亦将为埃拉贾大教堂 \\n尽到同样忠实的守护之责。', '它们今后亦将为埃拉贾大教堂尽到同样忠实的守护之责。'),
    ('《奥拉薇蓝色遗嘱》', '《奥拉薇的蓝色遗嘱》'),
]


def prepend_after_leading_nl(zh, prefix):
    """保持开头 \\n / \\r 换行结构不变（满足 T09），将排版标签插在首个正文行开头。"""
    m = re.match(r'^((?:\\n|\\r)+)', zh)
    if m:
        return m.group(1) + prefix + zh[m.end():]
    return prefix + zh


def is_target_doc(doc_name):
    return any(p in doc_name for p in TARGET_DOC_PATTERNS)


def load_protected_keys():
    """加载 T20 (cases.json) 保护键，以及任何在非 DOCUMENTS 场景中出现的共享键。"""
    protected = set()
    if os.path.exists(CASES_PATH):
        data = json.load(open(CASES_PATH, encoding='utf-8'))
        for c in data.get('cases', []):
            k = c.get('key')
            if k:
                protected.add(k)
    return protected


def compute_safe_doc_keys(entries):
    """返回仅存在于 DOCUMENTS（或在全场景所有实例几何一致）的安全 key 集合。"""
    doc_ids = set(e['id'] for e in entries)
    key_all_ids = collections.defaultdict(set)
    if os.path.exists(SCENE_TEXTS_PATH):
        for r in json.load(open(SCENE_TEXTS_PATH, encoding='utf-8')):
            k = r['text'].replace('\r', '\\r').replace('\n', '\\n').replace('\t', '\\t')
            k2 = r['text'].replace('\r', '').replace('\n', '\\n').replace('\t', '\\t')
            key_all_ids[k].add(r['id'])
            key_all_ids[k2].add(r['id'])

    safe = set()
    for k, ids in key_all_ids.items():
        # 只有该 key 对应的场景组件全部都在 DOCUMENTS 内，才允许自动放大字号（杜绝误伤 HUD/按钮/终端）
        if ids and ids.issubset(doc_ids):
            safe.add(k)
    return safe


def apply_v14_book_layout(table, stats):
    if not os.path.exists(INDEX_PATH) or not os.path.exists(FONT_METRICS_PATH):
        stats['v14_skipped'] = 1
        return

    entries = json.load(open(INDEX_PATH, encoding='utf-8'))
    fm = json.load(open(FONT_METRICS_PATH, encoding='utf-8'))
    protected_t20 = load_protected_keys()
    safe_keys = compute_safe_doc_keys(entries)

    cnt_explicit = 0
    cnt_quotes = 0
    cnt_ruled = 0
    cnt_flush = 0
    cnt_book_sized = 0

    # 1. 专项实机截图修复（同时对所有显式译文贯彻 v19 定名：庭院区->户外区、埃拉扬->埃拉贾、Ajeran->阿杰兰）
    for ek, zh in V14_EXPLICIT_FIXES.items():
        if ek in table:
            z = zh.replace('庭院区', '户外区').replace('埃拉扬', '埃拉贾')
            if re.search(r'\bajerans?\b', ek, re.I) and not re.search(r'\bajera\b', ek, re.I):
                z = z.replace('阿杰拉', '阿杰兰')
            table[ek] = z
            cnt_explicit += 1
    for nk, zh in V14_NEW_KEYS.items():
        table[nk] = zh.replace('庭院区', '户外区').replace('埃拉扬', '埃拉贾')
        cnt_explicit += 1

    # 2. 全量文档（图书、信件、日志、遗嘱、剪报、试卷、便条）：统一双引号（「」->“”）+ 统一术语（埃拉贾->埃拉扬、泵房->水泵室）+ 还原被压扁段落空行(\n\n) + 跨页连贯润色
    cb_done = set()
    cnt_para_restored = 0
    cnt_crosspage = 0
    for e in entries:
        is_cb = 'CURSE OF BLACKBRIDGE' in e['doc']
        k1 = e['text'].replace('\r', '\\r').replace('\n', '\\n').replace('\t', '\\t')
        k2 = e['text'].replace('\r', '').replace('\n', '\\n').replace('\t', '\\t')
        for k in (k1, k2):
            if k not in table or k in protected_t20 or k in cb_done or k in V14_EXPLICIT_FIXES:
                continue
            cb_done.add(k)
            v = table[k]
            if '「' in v or '」' in v:
                v = v.replace('「', '“').replace('」', '”')
                cnt_quotes += 1
            if '埃拉扬' in v:
                v = v.replace('埃拉扬', '埃拉贾')
            if '庭院区' in v:
                v = v.replace('庭院区', '户外区')
            if '泵房' in v:
                v = v.replace('泵房', '水泵室')
            if is_cb and k.startswith('       any years ago,') and v.startswith('       很多年前'):
                v = '　　' + v[7:]
            # 还原英文原版中因 \r\n\r\n 被压缩成单个 \n 而丢失的段落空行（排除含 >=4 连续空行叠加洞及分行诗/草稿本）
            en_norm = e['text'].replace('\r\n', '\n').replace('\r', '\n').rstrip()
            has_overlay_hole = bool(re.search(r'\S[^\n]*(?:\r?\n[ \t]*){4,}\S', e['text'])) and ('RED LETTER OFFICE' not in e['doc']) and ('THE WILL' not in e['doc'].upper())
            is_poem_or_draft = any(w in e['doc'].upper() for w in ('DRAFT - DOC', 'MEMORIAL CARD', 'SWIM BIRD', 'RED PRINCE', 'BLUE PRINCE', 'A NEW CLUE', 'BUNK JOUNRAL'))
            if not has_overlay_hole and not is_poem_or_draft and re.search(r'\n[ \t]*\n', en_norm) and len(en_norm) > 60:
                en_para_count = len(re.findall(r'\n[ \t]*\n', en_norm))
                zh_para_count = len(re.findall(r'\\n[ \t]*\\n', v.rstrip('\\n ')))
                if en_para_count > zh_para_count and not v.startswith('\\n') and '<pos=' not in v.lower():
                    if is_cb:
                        parts = re.split(r'(?:\\n)+', v)
                        if len(parts) >= 2:
                            rebuilt = []
                            for pi, seg in enumerate(parts):
                                if pi > 0 and seg.strip():
                                    s_strip = seg.lstrip(' ')
                                    if seg.startswith('  '):
                                        seg = '　　' + s_strip
                                elif pi == 0 and seg.startswith('   ') and not seg.startswith('　'):
                                    seg = '　　' + seg.lstrip(' ')
                                rebuilt.append(seg)
                            v_new = '\\n\\n'.join(p for p in rebuilt if p != '')
                            if v.endswith('\\n'):
                                v_new += '\\n'
                            if v_new != v:
                                v = v_new
                                cnt_para_restored += 1
                    else:
                        # 常规书信/日志/史书/便条：把句末标点或日期「日」后的单个 \n（允许末尾空格）补为 \n\n
                        v_new = re.sub(r'([。！？…”）日])[ \t]*\\n(?!\\n|\s*<size=|\s*——|\s*-)', r'\1\\n\\n', v)
                        if v_new != v:
                            v = v_new
                            cnt_para_restored += 1
            # 跨页句子信雅达润色
            for old_s, new_s in V14_CROSSPAGE_POLISH:
                if old_s in v:
                    v = v.replace(old_s, new_s)
                    cnt_crosspage += 1
            table[k] = v

    # 按 key 收集在目标文档中的所有实例
    key_entries = collections.defaultdict(list)
    for e in entries:
        if not is_target_doc(e['doc']):
            continue
        raw = e['text']
        clean_en = TAG_RE.sub('', raw).strip()
        if len(clean_en) < 4 or not re.search(r'[A-Za-z]', clean_en):
            continue
        k1 = raw.replace('\r', '\\r').replace('\n', '\\n').replace('\t', '\\t')
        k2 = raw.replace('\r', '').replace('\n', '\\n').replace('\t', '\\t')
        key = k1 if k1 in table else (k2 if k2 in table else None)
        if not key or key in protected_t20 or key not in safe_keys:
            continue
        key_entries[key].append(e)

    # 3. 横线本草稿书（A NEW CLUE / RED PRINCE / BLUE PRINCE DRAFT）HandROTE 精确锁定横线行距
    # 注意：必须要求该 key 的全部实例都在 DRAFT - DOC 且为 HandROTE，绝不污染与印刷版绘本（如 RED PRINCE P4）共享的 key！
    ruled_done = set()
    for key, elist in key_entries.items():
        if not all(('DRAFT - DOC' in x['doc'] and x['font'] == 'HandROTE SDF - marion' and x['ls'] > 20) for x in elist):
            continue
        e = elist[0]
        if e['text'].count('\n') < 2:
            continue
        zh = table[key]
        zl = zh.lower()
        if any(t in zl for t in ('<size=', '<line-height=', '<pos=', '<voffset=', '<cspace=')):
            continue
        fi = fm.get(e['font'])
        if not fi:
            continue
        en_lh = fi['lineHeight'] / fi['pointSize'] + e['ls'] / 100.0
        # 选定合适字号（不超宽导致额外折行），通常 85%~90%
        sd_w, sd_h = e['size_delta']
        mg_l, mg_t, mg_r, mg_b = e['margin']
        box_w = max(0.05, sd_w - mg_l - mg_r)
        unit_scale = 1.0 if e.get('ortho', 0) else 0.1
        eff_fs = e['fs'] * unit_scale
        en_lines = e['text'].count('\n') + 1

        chosen_pct = 75
        for pct in (90, 85, 80, 75, 70, 65):
            cand = f'<size={pct}%>{zh}'
            nl, _, _, mw, _, _, _ = simulate_layout(
                cand, box_w, eff_fs, fi, True,
                e['ls'], e['ps'], e['cs'], e['ws'], e['style'], e['wrap'], unit_scale
            )
            if nl <= en_lines and mw <= box_w * 0.98:
                chosen_pct = pct
                break

        fs_zh = e['fs'] * (chosen_pct / 100.0)
        lh_abs = round(e['fs'] * en_lh - (e['ls'] / 100.0) * fs_zh, 2)
        if lh_abs > 0.5:
            table[key] = prepend_after_leading_nl(zh, f'<size={chosen_pct}%><line-height={lh_abs}>')
            ruled_done.add(key)
            cnt_ruled += 1

    # 4. 整书/整套统一基准字号饱满化 + Flush (ha==16) 反拉裂修复
    # 第一遍：为每本目标文档收集多行正文候选，计算「整书统一基准字号」
    doc_candidates = collections.defaultdict(list)  # doc -> list of (key, elist, ideal_pct)
    for key, elist in key_entries.items():
        if key in ruled_done or key in V14_EXPLICIT_FIXES:
            continue
        zh = table[key]
        zl = zh.lower()
        # 检查是否所有实例都是多行正文或 Flush
        e0 = elist[0]
        fi = fm.get(e0['font'])
        unit_scale = 1.0 if e0.get('ortho', 0) else 0.1
        eff_fs = e0['fs'] * unit_scale
        sd_w, sd_h = e0['size_delta']
        mg_l, mg_t, mg_r, mg_b = e0['margin']
        box_w = max(0.05, sd_w - mg_l - mg_r)
        box_h = max(0.05, sd_h - mg_t - mg_b)

        is_flush = any(x['ha'] == 16 for x in elist)
        zh_nl_cur, zh_h, zh_pitch, _, zh_lw, _, _ = simulate_layout(
            zh, box_w, eff_fs, fi, True,
            e0['ls'], e0['ps'], e0['cs'], e0['ws'], e0['style'], e0['wrap'], unit_scale
        )

        # 只要是 Flush (ha==16) 多行框，若含特殊手工标签或叠加洞也要先加 <align=justified> 防止末行拉裂
        has_manual_layout = any(t in zl for t in ('<line-height=', '<pos=', '<voffset=', '<cspace=', '<align=', '<alpha='))
        starts_with_size = bpjp_has_size_tag(zh)
        has_overlay_hole = any(
            re.search(r'\S[^\n]*(?:\r?\n[ \t]*){4,}\S', x['text'])
            and ('RED LETTER OFFICE' not in x['doc'])
            and ('THE WILL' not in x['doc'].upper())
            and ('As is tradition' not in x['text'])
            for x in elist
        )

        if is_flush and zh_nl_cur >= 2 and '<align=' not in zl and '<pos=' not in zl:
            if has_manual_layout or starts_with_size or has_overlay_hole:
                table[key] = prepend_after_leading_nl(zh, '<align=justified>')
                cnt_flush += 1
                continue

        # 跳过已手工精调排版标签、自带开头 <size=...>、极小弹窗(fs<1.2)、或正文中间含 >=4 连续空行叠加洞（如门厅信/墓穴信/实验室3,4,9,11）的条目！
        if has_manual_layout or starts_with_size or has_overlay_hole or e0['fs'] < 1.2:
            continue

        en_nl, en_h, en_pitch, _, _, _, _ = simulate_layout(
            e0['text'], box_w, eff_fs, fi, False,
            e0['ls'], e0['ps'], e0['cs'], e0['ws'], e0['style'], e0['wrap'], unit_scale
        )
        zh_nl = zh_nl_cur
        h_ratio = (zh_h / en_h) if en_h > 0.001 else 1.0

        # 仅处理多行正文 (信件/遗嘱 < 0.88 以确保多页全纳入统一字号；图书/日志/便条 < 0.80) 或 Flush 防拉裂框 (ha == 16 且 zh_nl >= 2)
        hr_thresh = 0.88 if ('LETTER' in e0['doc'].upper() or 'THE WILL' in e0['doc'].upper()) else 0.80
        if not ((en_nl >= 3 and h_ratio < hr_thresh) or (is_flush and zh_nl >= 2)):
            continue

        # 估算该框的理想字号（实机标定版：绝不叠 <line-height>，严格 <= 英文高度 94% 杜绝出界与压插画！）
        ideal = 105
        best_err = 999.0
        target_h = min(en_h * 0.90, box_h * 0.88)
        for pct in range(95, 120, 5):
            cand = f'<size={pct}%>{zh}'
            nl, h, _, mw, _, _, _ = simulate_layout(
                cand, box_w, eff_fs, fi, True,
                e0['ls'], e0['ps'], e0['cs'], e0['ws'], e0['style'], e0['wrap'], unit_scale
            )
            if h > box_h * 0.92 or h > en_h * 0.95 or mw > box_w * 1.01:
                continue
            err = abs(h / max(0.001, target_h) - 1.0)
            if err < best_err:
                best_err = err
                ideal = pct

        doc_candidates[e0['doc']].append((key, elist, ideal, is_flush))

    # 第二遍：每本书/每封信/每份遗嘱取统一安全字号（信件与遗嘱强一致：所有页共享同一安全字号，杜绝第1/2/3/4/5页一大一小！）
    for doc, items in doc_candidates.items():
        ideals = [it[2] for it in items]
        book_pct = int(round(statistics.median(ideals) / 5.0) * 5) if ideals else 100
        # 书本正文统一基准：长篇小说、遗嘱、日志与信件优先 95%~100% 精致字号 + 舒展行距（方块字行间留白舒适、绝不局促），
        # 杂志专栏优先 105%~115%
        is_letter = 'LETTER' in doc.upper()
        is_will = 'THE WILL' in doc.upper()
        is_novel = ('CURSE OF BLACKBRIDGE' in doc or 'HISTORY OF ORINDIA' in doc or 'DIARY - doc' in doc or 'Logbook' in doc or 'FOREMANS LOG' in doc or 'POSTCARD' in doc or 'SCHOOL SPEECH' in doc or doc == 'RED PRINCE - doc')
        is_magazine = ('DRAFTING STRATEGY' in doc or 'Exam' in doc or 'TROPHY' in doc)
        max_cap = 115 if is_magazine else (100 if (is_novel or is_letter or is_will) else 105)
        book_pct = max(90, min(max_cap, book_pct))

        def fits_all(elist_check, cand_str):
            for e in elist_check:
                fi = fm.get(e['font'])
                unit_scale = 1.0 if e.get('ortho', 0) else 0.1
                eff_fs = e['fs'] * unit_scale
                box_w = max(0.05, e['size_delta'][0] - e['margin'][0] - e['margin'][2])
                box_h = max(0.05, e['size_delta'][1] - e['margin'][1] - e['margin'][3])
                en_nl, en_h, _, _, _, _, _ = simulate_layout(
                    e['text'], box_w, eff_fs, fi, False,
                    e['ls'], e['ps'], e['cs'], e['ws'], e['style'], e['wrap'], unit_scale
                )
                zh_nl, zh_h, _, zh_mw, _, _, _ = simulate_layout(
                    cand_str, box_w, eff_fs, fi, True,
                    e['ls'], e['ps'], e['cs'], e['ws'], e['style'], e['wrap'], unit_scale
                )
                # 硬红线：中文绝对高度必须严格 <= 英文原版高度的 95%（杜绝压插画、压签名、掉出页底！）
                h_limit = min(en_h * 0.95, box_h * 0.92) if en_h <= box_h * 1.02 else en_h * 0.95
                if zh_h > h_limit or zh_mw > box_w * 1.01:
                    return False
            return True

        # 信件与遗嘱多页统一：先求整份文档所有页都能同时安全放下的最高统一 (pct, lh_pct)，杜绝页间字号跳变！
        if (is_letter or is_will) and len(items) >= 2:
            # 仅对常规正行距/轻负行距(ls > -25) 且正文中不含内联 <size=>（防 T16d 跨字号高行距告警）的信件启用 108% 舒展行距
            allow_lh = (
                all(all(x['ls'] > -25 for x in it[1]) for it in items)
                and all('<size=' not in table[it[0]].lower() for it in items)
            )
            unified_choice = None
            for pct in range(book_pct, 80, -5):
                for lh_pct in ((108, 0) if allow_lh else (0,)):
                    lh_tag = f'<line-height={lh_pct}%>' if lh_pct > 0 else ''
                    all_ok = True
                    for key, elist, _, is_flush in items:
                        zh = table[key]
                        pa = '<align=justified>' if is_flush else ''
                        cand = prepend_after_leading_nl(zh, f'{pa}<size={pct}%>{lh_tag}')
                        if not fits_all(elist, cand):
                            all_ok = False
                            break
                    if all_ok:
                        unified_choice = (pct, lh_pct)
                        break
                if unified_choice is not None:
                    break
            if unified_choice is not None:
                u_pct, u_lh = unified_choice
                u_lh_tag = f'<line-height={u_lh}%>' if u_lh > 0 else ''
                for key, elist, _, is_flush in items:
                    zh = table[key]
                    pa = '<align=justified>' if is_flush else ''
                    table[key] = prepend_after_leading_nl(zh, f'{pa}<size={u_pct}%>{u_lh_tag}')
                    cnt_book_sized += 1
                    if is_flush:
                        cnt_flush += 1
                continue

        for key, elist, _, is_flush in items:
            zh = table[key]
            # 《抽选策略》左栏顶部装饰横线安全避让（仅针对 ha==16 且高栏 box_h > 6.5 的顶栏）
            is_ds_top_col = (
                'DRAFTING STRATEGY' in doc and is_flush
                and all((x['size_delta'][1] - x['margin'][1] - x['margin'][3]) > 6.5 for x in elist)
            )
            prefix_align = '<align=justified>' if is_flush else ''
            # 寻找 <= book_pct 且对所有实例都严格 <= 英文高度 95% 且 <= 框高 92% 的最大安全组合
            chosen = None
            allow_item_lh = all(x['ls'] > -25 for x in elist) and ('<size=' not in zh.lower())
            lh_choices = ((110, 0) if is_novel else ((108, 0) if is_letter else (0,))) if allow_item_lh else (0,)
            for pct in range(book_pct, 80, -5):
                top_pad = '<voffset=-0.25>' if is_ds_top_col else ''
                for lh_pct in lh_choices:
                    lh_tag = f'<line-height={lh_pct}%>' if lh_pct > 0 else ''
                    cand = prepend_after_leading_nl(zh, f'{prefix_align}{top_pad}<size={pct}%>{lh_tag}')
                    if fits_all(elist, cand):
                        chosen = cand
                        break
                if chosen is not None:
                    break

            if chosen is not None:
                table[key] = chosen
                cnt_book_sized += 1
                if is_flush:
                    cnt_flush += 1
            elif is_flush:
                # 即使字号不能放大，也必须修掉 Flush 末行拉裂
                table[key] = prepend_after_leading_nl(zh, '<align=justified>')
                cnt_flush += 1

    stats['v14_explicit'] = cnt_explicit
    stats['v14_quotes'] = cnt_quotes
    stats['v14_para_restored'] = cnt_para_restored
    stats['v14_crosspage_polish'] = cnt_crosspage
    stats['v14_ruled_drafts'] = cnt_ruled
    stats['v14_flush_fixed'] = cnt_flush
    stats['v14_book_sized'] = cnt_book_sized
