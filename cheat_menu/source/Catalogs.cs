using System;
using System.Collections.Generic;
using UnityEngine;

namespace BluePrinceCheatMenu
{
    internal sealed class ItemEntry
    {
        public string ChineseName;
        public string EnglishName;
        public string PickupEvent;
        public int Category; // 1=常用工具, 2=钥匙&芯片, 3=合成&特殊
        public string SearchKey;

        public ItemEntry(string zh, string en, string ev, int cat)
        {
            ChineseName = zh;
            EnglishName = en;
            PickupEvent = ev;
            Category = cat;
            SearchKey = (zh + " " + en + " " + ev).ToLowerInvariant();
        }
    }

    internal static class ItemCatalog
    {
        // 全部事件名均从 Mount Holly Estate.unity Global Manager (FSM 334073) globalTransitions 逐字节核对
        public static readonly ItemEntry[] All =
        {
            // 1 = 常用工具 & 消耗品
            new ItemEntry("放大镜", "Magnifying Glass", "Magnifying Glass Pickup", 1),
            new ItemEntry("铲子", "Shovel", "Shovel Pickup", 1),
            new ItemEntry("大锤", "Sledge Hammer", "Sledge Hammer Pickup", 1),
            new ItemEntry("开锁工具", "Lock Pick Kit", "Lock Pick Pickup", 1),
            new ItemEntry("门禁卡", "Keycard", "Keycard Pickup", 1),
            new ItemEntry("象牙骰子", "Ivory Dice", "Ivory Dice Pickup", 1),
            new ItemEntry("金属探测器", "Metal Detector", "Metal Detector Pickup", 1),
            new ItemEntry("罗盘", "Compass", "Compass Pickup", 1),
            new ItemEntry("电池组", "Battery Pack", "Battery Pack Pickup", 1),
            new ItemEntry("跑鞋", "Running Shoes", "Running Shoes Pickup", 1),
            new ItemEntry("睡眠眼罩", "Sleeping Mask", "Sleeping Mask Pickup", 1),
            new ItemEntry("盐瓶", "Salt Shaker", "Salt Shaker Pickup", 1),
            new ItemEntry("零钱包", "Coin Purse", "Coin Purse Pickup", 1),
            new ItemEntry("优惠券册", "Coupon Book", "Coupon Book Pickup", 1),
            new ItemEntry("幸运兔脚", "Lucky Rabbit's Foot", "Lucky Rabbbit's Foot Pickup", 1),
            new ItemEntry("洒水壶", "Watering Can", "Watering Can Pickup", 1),
            new ItemEntry("齿轮扳手", "Gear Wrench", "Gear Wrench Pickup", 1),
            new ItemEntry("通行证", "Hall Pass", "Hall Pass Pickup", 1),
            new ItemEntry("藏宝图", "Treasure Map", "Treasure Map Pickup", 1),
            new ItemEntry("断裂的拉杆", "Broken Lever", "Broken Lever Pickup", 1),
            new ItemEntry("望远镜", "Telescope", "Telescope Pickup", 1),
            new ItemEntry("秒表", "Stopwatch", "Stopwatch Pickup", 1),
            new ItemEntry("驱虫剂", "Repellent", "Repellent Pickup", 1),
            new ItemEntry("午餐盒", "Lunch Box", "Luch Box Pickup", 1),
            new ItemEntry("升级磁盘", "Upgrade Disk", "Upgrade Disk Pickup", 1),
            new ItemEntry("零用钱代币", "Allowance Token", "Allowance Token Pickup", 1),

            // 2 = 钥匙 & 芯片
            new ItemEntry("银钥匙", "Silver Key", "Silver Key Pickup", 2),
            new ItemEntry("棱镜钥匙", "Prism Key", "Prism Key Pickup", 2),
            new ItemEntry("秘密花园钥匙", "Secret Garden Key", "Secret Garden Key Pickup", 2),
            new ItemEntry("地下室钥匙", "Basement Key", "Basement Key Pickup", 2),
            new ItemEntry("车钥匙", "Car Keys", "Car Keys Pickup", 2),
            new ItemEntry("日记钥匙", "Diary Key", "Diary Key Pickup", 2),
            new ItemEntry("发条钥匙", "Wind-Up Key", "Wind-Up Key pickup", 2),
            new ItemEntry("8号钥匙", "Key 8", "Key 8 Pickup", 2),
            new ItemEntry("圣所钥匙 (46)", "Sanctum Key", "Key 46 Pickup", 2),
            new ItemEntry("艾瑞斯之钥", "Key of Aries", "Key of Aries Pickup", 2),
            new ItemEntry("金库钥匙 149", "Vault Key 149", "Saftey Deposit Key 149 Pickup", 2),
            new ItemEntry("金库钥匙 233", "Vault Key 233", "Saftey Deposit Key 233 Pickup", 2),
            new ItemEntry("金库钥匙 304", "Vault Key 304", "Saftey Deposit Key 304 Pickup", 2),
            new ItemEntry("金库钥匙 370", "Vault Key 370", "Saftey Deposit Key 370 Pickup", 2),
            new ItemEntry("文件柜钥匙 1", "Cabinet Key 1", "Cabinet Key Pickup", 2),
            new ItemEntry("文件柜钥匙 2", "Cabinet Key 2", "Cabinet Key 2 Pickup", 2),
            new ItemEntry("文件柜钥匙 5", "Cabinet Key 5", "Cabinet Key 5 Pickup", 2),
            new ItemEntry("微芯片 1", "Microchip 1", "Microchip 1 Pickup", 2),
            new ItemEntry("微芯片 2", "Microchip 2", "Microchip 2 Pickup", 2),
            new ItemEntry("微芯片 3", "Microchip 3", "Microchip 3 Pickup", 2),

            // 3 = 工坊合成 & 特殊道具
            new ItemEntry("取火镜 (合成)", "Burning Glass", "Burning Glass Pickup", 3),
            new ItemEntry("探测铲 (合成)", "Detector Shovel", "Detector Shovel Pickup", 3),
            new ItemEntry("探测杖 (合成)", "Dowsing Rod", "Dowsing Rod Pickup", 3),
            new ItemEntry("电磁铁 (合成)", "Electromagnet", "ElectroMagnet Pickup", 3),
            new ItemEntry("风钻 (合成)", "Jack Hammer", "Jack Hammer Pickup", 3),
            new ItemEntry("幸运钱包 (合成)", "Lucky Purse", "Lucky Purse Pickup", 3),
            new ItemEntry("撬锁扩音器 (合成)", "Pick Sound Amplifier", "Pick Sound Amplifier Pickup", 3),
            new ItemEntry("动力锤 (合成)", "Power Hammer", "Power Hammer Pickup", 3),
            new ItemEntry("纸王冠", "Paper Crown", "Paper Crown Pickup", 3),
            new ItemEntry("王冠", "Crown of the Blueprints", "Crown Pickup", 3),
            new ItemEntry("皇家权杖", "Royal Scepter", "Royal Scepter Pickup", 3),
            new ItemEntry("诅咒人偶", "Cursed Effigy", "Cursed Effigy Pickup", 3),
        };
    }

    internal enum TeleportMode
    {
        IndoorRoom = 0,
        Outdoor = 1,
        Underground = 2,
        Room46 = 3,
    }

    internal static class DocLabelCatalog
    {
        // 为主要书本、日记、红信、手册提供中文别名，其余自动保留英文原名并支持模糊搜索
        public static readonly Dictionary<string, string> KnownLabels = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase)
        {
            { "A NEW CLUE - doc", "《新线索》" },
            { "A NEW CLUE DRAFT - DOC", "《新线索》草稿" },
            { "RED PRINCE - doc", "《红王子》" },
            { "RED PRINCE DRAFT - DOC", "《红王子》草稿" },
            { "BLUE PRINCE DRAFT - DOC", "《蓝途王子》草稿" },
            { "SWIM BIRD - doc", "《游泳鸟》" },
            { "REALM & RUNE  - doc", "《国度与符文》" },
            { "REALM & RUIN  - doc", "《国度与废墟》" },
            { "HISTORY OF ORINDIA - doc", "《奥林迪亚史》" },
            { "HISTORY OF ORINDIA first edition - doc", "《奥林迪亚史》初版" },
            { "CURSE OF BLACKBRIDGE - doc", "《黑桥的诅咒》" },
            { "FIXED STARS - doc", "《恒星志》" },
            { "REDDINGTON GUIDE - doc", "《雷丁顿指南》" },
            { "DRAFTING STRATEGY VOL 1 - doc", "《抽选策略 第1卷》" },
            { "DRAFTING STRATEGY VOL 2 - doc", "《抽选策略 第2卷》" },
            { "DRAFTING STRATEGY VOL 3 - doc", "《抽选策略 第3卷》" },
            { "DRAFTING STRATEGY VOL 4 - doc", "《抽选策略 第4卷》" },
            { "DRAFTING STRATEGY VOL 5 - doc", "《抽选策略 第5卷》" },
            { "BUNK JOUNRAL - doc", "上下铺儿童日记" },
            { "DIARY - doc", "夫人日记" },
            { "Gardener's Logbook - doc", "园丁日志" },
            { "Revane's Logbook - doc", "雷瓦恩日志" },
            { "PUMP MANUAL - doc", "水泵室操作手册" },
            { "MT HOLLY SCRAPBOOK - doc", "霍利山剪贴簿" },
            { "MT HOLLY RECORDS - doc", "霍利山档案记录" },
            { "ARCHIVE clippings 1 - doc", "档案馆剪报 1" },
            { "ARCHIVE clippings 2 - doc", "档案馆剪报 2" },
            { "LIBRARY BOOK  - doc", "图书馆借阅簿 1" },
            { "LIBRARY BOOK2  - doc", "图书馆借阅簿 2" },
            { "THE WILL - DOC", "赫伯特遗嘱" },
            { "THE DEED - DOC", "庄园地契" },
            { "MORNING PAPER - doc", "晨报" },
            { "SCHOOL SPEECH - doc", "校园演讲稿" },
            { "RED LETTER BOMB SHELTER - doc", "红信（防空洞）" },
            { "RED LETTER BOUDOIR - doc", "红信（闺房）" },
            { "RED LETTER DRAWING - doc", "红信（客厅）" },
            { "RED LETTER OFFICE - doc", "红信（办公室）" },
            { "RED LETTER STUDY - doc", "红信（书房）" },
            { "RED LETTER UNDERGROUND - doc", "红信（地下）" },
            { "ENTRANCE LETTER - doc", "门厅信件" },
            { "INHERITRANCE LETTER - doc", "继承信" },
            { "TOMB LETTER - doc", "墓穴信件" },
            { "FREEZER LETTER - doc", "冷冻室信件" },
            { "PARLOR LETTER - doc", "会客厅信件" },
            { "DAD LETTER - doc", "父亲的信" },
            { "MOM  LETTER - doc", "母亲的信" },
            { "SERVANT LETTER - doc", "仆人信件" },
            { "Classroom Final Exam - doc", "教室期末考试" },
        };

        public static int Classify(string name, bool hasPageTurn)
        {
            string u = name.ToUpperInvariant();
            if (hasPageTurn || u.Contains("DRAFTING STRATEGY") || u.Contains("RED PRINCE") || u.Contains("BLUE PRINCE")
                || u.Contains("NEW CLUE") || u.Contains("SWIM BIRD") || u.Contains("REALM &") || u.Contains("ORINDIA")
                || u.Contains("BLACKBRIDGE") || u.Contains("FIXED STARS") || u.Contains("GUIDE") || u.Contains("DIARY")
                || u.Contains("JOUNRAL") || u.Contains("JOURNAL") || u.Contains("LOGBOOK") || u.Contains("MANUAL")
                || u.Contains("SCRAPBOOK") || u.Contains("RECORDS") || u.Contains("LIBRARY BOOK") || u.Contains("CLIPPINGS"))
                return 1; // 书本/日记
            if (u.Contains("RED LETTER") || u.Contains("LETTER") || u.Contains("WILL") || u.Contains("DEED") || u.Contains("SPEECH") || u.Contains("PAPER"))
                return 2; // 红信/信件
            if (u.Contains("MEMO") || u.Contains("LAB ") || u.Contains("NOTE") || u.Contains("TROVE"))
                return 3; // 实验室/备忘录/纸条
            return 4; // 试卷/照片/其他
        }
    }
}
