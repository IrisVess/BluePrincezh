"""Hand-written Chinese for icon texts whose wording had to change to fit the icon gaps.

Template syntax inside a zh string (lines separated by literal \\n):
  {P:english prefix}  -> <pos=Xem>, X = width of that English prefix in the game font
                         (= where the English text resumes after the icon)
  {R:english prefix}  -> <pos=Xem> chosen so that the FOLLOWING text ends right before the
                         point where that English prefix ends (right-anchoring before an icon)
Every segment is checked so it does not run into the next icon.
"""
import json, os, re, sys
sys.argv = [sys.argv[0], sys.argv[1]]
work = sys.argv[1]
HERE = os.path.dirname(os.path.abspath(__file__))

F = json.load(open(os.path.join(HERE, '..', 'align', 'font_metrics.json'), encoding='utf-8'))
T = json.load(open(os.path.join(HERE, '..', 'align', 'tmp_texts.json'), encoding='utf-8'))
master = json.load(open(os.path.join(work, 'master.json'), encoding='utf-8'))
K_CJK, MARGIN = 0.71, 0.12
TAG = re.compile(r'<[^>]+>')
CJK = re.compile(r'[⺀-鿿豈-﫿＀-￯　-〿‘-”…·→]')

def yaml_unquote(s):
    s = s.strip()
    if s.startswith('"') and s.endswith('"'):
        s = s[1:-1]; s = re.sub(r'\\\n\s*', '', s); s = re.sub(r'\n\s*\n\s*', '\\\\n', s)
        s = re.sub(r'\n\s*', ' ', s); s = s.replace('\\"', '"')
    return s
settings = {}
for t in T:
    if t['font'] in F:
        settings.setdefault(yaml_unquote(t['text']), []).append(t)

def adv(font, c, cs, ws):
    f = F[font]; a = f['adv'].get(str(ord(c)))
    if a is None: a = f['adv'].get('32', 10) * 2
    return a / f['pointSize'] + cs / 100 + (ws / 100 if c == ' ' else 0)
def _walk(st, s, cjk):
    base = float(st['size']); scale = 1.0; w = 0.0
    for tok in re.findall(r'<[^>]+>|.', s, re.S):
        if tok.startswith('<') and len(tok) > 1:
            m = re.match(r'<size=([\d.]+)(%?)>', tok)
            if m: scale = float(m.group(1)) / 100 if m.group(2) else float(m.group(1)) / base
            elif tok.startswith('</size'): scale = 1.0
            continue
        if cjk and CJK.match(tok): w += (K_CJK + (st['cs'] or 0) / 100) * scale
        else: w += adv(st['font'], tok, st['cs'] or 0, st['ws'] or 0) * scale
    return w
def wen(st, s): return _walk(st, s, False)
def wzh(st, s): return _walk(st, s, True)

LEAD20 = ' ' * 20
M = {}   # id -> template
M['495'] = '每天一次，抽选时你可以\\n用{P:equip                           }来无视\\n任意一间<color=#CB2424>红色房间</color>的负面效果。'
M['497'] = '按{P:Press         }即可在宅邸任意房间中使用。\\n\\n从明天起，  该平面图\\n将从宅邸和抽选池中\\n移除一周。'
M['1660'] = '按{P:Press        }即可在宅邸任意房间中使用。\\n\\n从明天起，  该平面图\\n将从宅邸和抽选池中\\n移除一周。'
M['500'] = '在接下来的一分钟内，以下情况不会消耗：\\n{P:lose       }进入房间时，{P:lose       when entering rooms,       }开门时，{P:lose       when entering rooms,       when opening doors or        }抽选特殊房间时。\\n'
M['1342'] = '每天第一次找到秒表时，在接下来的一分钟内不会消耗：\\n{P:lose      }进入房间时，{P:lose      when entering rooms,      }开门时，{P:lose      when entering rooms,      when opening doors or       }抽选特殊房间时。\\n'
M['1164'] = '不会损失{P:You will not lose       }，当你在\\n两条相邻的<color=#DE7E27>走廊</color>之间移动时。\\n\\n从相邻<color=#DE7E27>走廊</color>抽选的\\n<color=#DE7E27>走廊</color>不花费{P:<color=#DE7E27>Hallway</color> do not cost        }。'
M['1174'] = '进房间不再增减{P:You no longer lose or gain    }。\\n\\n每次抽选到<size=2.3><color=#BF1717>礼拜堂</color></size>时，\\n你都会失去{P:drafting, lose    }\\n\\n如果你抽选了<size=2.3><color=#BF1717>礼拜堂</color></size>，将你的{P:If you ever draft <size=2.3><color=#BF1717>CHAPEL</color></size>, set your    }归{P:If you ever draft <size=2.3><color=#BF1717>CHAPEL</color></size>, set your    to  }'
M['1180'] = '抽选时，你可以不挑选\\n平面图，而是使用{P:a floorplan, you may use      }\\n来替你决定平面图。\\n\\n如果这样做，获得  <size=5>5     </size>并无视\\n任何额外{P:any additional      }花费\\n'
M['1600'] = '每天一次，抽选时你可以装备\\n{P:                         }，可无视任意房间的\\n负面效果：{P:effect of any one              }'
M['1602'] = '另外再获得<size=2.4><color=#9D7052> 一堆土 </color></size>，如果\\n宅邸中有{P:you have a                    }，\\n就能获得。'
M['1603'] = '另外再获得<size=2.4><color=#F5DC3F> 两个水果 </color></size>，如果\\n宅邸中有{P:you have a                              }，\\n就能获得。'
M['1605'] = '第一次进入每个<color=#56A24F>绿色房间</color>时， \\n{R:' + LEAD20 + 'use}用{P:' + LEAD20 + 'use       }以获得{P:' + LEAD20 + 'use       to gain }<size=5>1     </size>。\\n'
M['1606'] = '第一次进入每个<color=#56A24F>绿色房间</color>时， \\n{R:     use}用{P:     use      }以获得{P:     use      to gain }<size=5>1    </size>。\\n'
M['1608'] = '你可以使用{P:You may use              }\\n在房间名录中永久移除\\n一个房间的<color=#DE9CDC>宝石花费</color>。'
M['1609'] = '你可以使用{P:You may use      }，\\n在抽选时随机抽一张新平面图，\\n代替呈现给你的选项之一。'
M['1623'] = '如果你想进一步了解\\n某个房间的详情，\\n只需在宅邸中按下{P:your house, press      }来\\n打开名录。'
M['1646'] = '<size=1.8>你无需缴纳什一税。</size>\\n\\n改为获得{P:Instead,  gain            }，每天\\n首次进入{P:you enter                     }时\\n（拥有此能力期间）。'
M['1647'] = '<size=1.8>你不再缴纳什一税。</size>\\n\\n改为获得{P:Instead,  gain            }，每天\\n首次进入{P:you enter                     }时\\n（拥有此能力期间）。'
M['1668'] = '抽选时，你可以不挑选\\n平面图，而是掷骰子\\n让它替你决定平面图。\\n\\n这样做可获得{P:If you do, gain         }'
M['2013'] = '进入房间时自动收集{P:Automatically collect       }和{P:Automatically collect       and      }\\n。'
M['2117'] = '每当你吃下食物并\\n获得{P: gain     }，额外再获得{P: gain     ,  gain an extra        }'
M['2118'] = '每当你吃下食物并\\n获得{P: gain     }，额外再获得{P: gain     ,  gain an extra      }。'
M['2202'] = '在此界面中更改手柄设置。\\n按{P:Press            }完成设置。'
M['2203'] = '在此界面中更改鼠标设置。\\n按{P:Press            }完成设置。'
M['2356'] = '减少{P:Lose less       }消耗：在庄园及庭院中长途移动时。'

# dinner bonus lines (Rank Font): "Plus an additional [N steps] if you / have a [ROOM] in your house."
for e in master:
    en = e['en']
    if not en.startswith(('Plus an additional', '   Plus an additional')) or '<size' in en:
        continue
    L = en.split('\\n')
    g0 = re.match(r'^(\s*Plus an additional +)', L[0]).group(1)
    if len(L) == 2 and L[1].startswith(('have a', 'a ')):
        g1 = re.match(r'^((?:have an?|a) +)', L[1]).group(1)
        if L[1].startswith('a '):
            M[str(e['id'])] = '另外再获得{P:%s}，若你家有\\n{P:%s}。' % (g0, g1)
        else:
            M[str(e['id'])] = '另外再获得{P:%s}，如果你的\\n家有{P:%s}。' % (g0, g1)
    elif len(L) == 3 and L[1].startswith('have a'):
        g1 = re.match(r'^(have an? +)', L[1]).group(1)
        M[str(e['id'])] = '另外再获得{P:%s}，若\\n家有{P:%s}\\n就能获得。' % (g0, g1)
    elif len(L) == 3 and L[1].lstrip().startswith('if you have'):
        g1 = re.match(r'^(\s*if you have an? +)', L[1]).group(1)
        lead2 = re.match(r'^(\s*)', L[2]).group(1)
        M[str(e['id'])] = '   另外再获得\\n  如果你家有\\n{P:%s}的话。' % lead2


# ---- icon descriptions found by qa_lessons (C): reworded so the text before each icon fits ----
M['1379'] = '抽选时，你第一次抽到<color=#DE1C1C><b>红色房间</b></color>时，可以将它从今天的抽选池中移除。\\n\\n如果这样做，获得{P:If you do, gain       }并重抽平面图。\\n\\n'
for _i, _sp in (('1380', ' ' * 19), ('1381', ' ' * 15)):
    M[_i] = '此项服务花费{P:THIS SERVICE COSTS%s}，并将你\\n\\n<size=10>全部</size>  剩余的{P:<size=10>ALL</size>  OF YOUR  REMAINING           }兑换成\\n\\n你的  <size=9><color=#FFF3A7>零用钱</color>' % _sp
M['1421'] = '{P:     }代表你还剩多少\\n可用于探索的体力。\\n\\n每次进入一个房间，\\n你都会失去 1{P:you will lose 1    }\\n\\n当你没有任何剩余的{P:When you no longer have any     }时\\n你必须{P:you must                   }'
M['1528'] = '你想使用<color=#49AB2E>暖房</color>吗？\\n将此平面图的稀有度重置为{P:RESET this floorplan\'s rarity to                 }'
M['1643'] = '更有可能找到{P:Greater chance of finding        }和{P:Greater chance of finding        and     }\\n\\n挖掘时，大幅提升找到{P:Much greater chance of finding       }和\\n的机会。'
M['1644'] = '更有可能找到{P:Greater chance of finding       }和{P:Greater chance of finding       and    }\\n\\n挖掘时，大幅提升找到{P:Much greater chance of finding       }和\\n的机会。'
M['2046'] = '抽选时，你可以{P:While drafting,  you may                          }一次\\n在抽出新平面图之后。'
M['2115'] = '今天到达第 <size=5>5</size> 排时，\\n获得 <size=5>10</size>{P:today, gain <size=5>10</size>     }'
M['2119'] = '每当你通过进食获得{P:Whenever you gain       }时，\\n获得双倍的{P:gain twice that many      }'
M['2124'] = '戴着睡眠眼罩第一次\\n进入每间<color=#AE7EB7>卧室</color>时，获得{P:with the Sleep Mask, gain         }'
M['2125'] = '戴着睡眠眼罩第一次\\n进入每间卧室时，获得{P:with the Sleep Mask, gain            }'
M['2126'] = '戴着睡眠眼罩第一次\\n进入每间卧室时，获得{P:with the Sleep Mask, gain          }'
M['2234'] = '节省{P:Save           }，每次在庄园内\\n购物都适用。'
M['2235'] = '节省{P:Save         }，每次在庄园内\\n购物都适用。'
M['2393'] = '每天第一次到达\\n新的一排时，\\n获得{P:gain     }'
M['2429'] = '你必须拥有{P:You must have                                    }才能抽选'

by_id = {str(e['id']): e for e in master}
out, problems = {}, []
for i, tpl in M.items():
    e = by_id[i]; sts = settings.get(e['en'])
    if not sts:
        problems.append((i, 'no scene settings')); continue
    st = sts[0]
    en_lines = e['en'].split('\\n'); zl = tpl.split('\\n')
    if len(en_lines) != len(zl):
        problems.append((i, 'line count %d vs %d' % (len(en_lines), len(zl)))); continue
    new_lines = []
    for el, line in zip(en_lines, zl):
        parts = re.split(r'(\{[PR]:.*?\})', line)
        # gap starts on this English line (for overlap checks)
        gap_starts = [wen(st, el[:m.start()]) for m in re.finditer(r' {3,}', el) if m.start() > 0]
        res, cursor = '', 0.0
        k = 0
        while k < len(parts):
            p = parts[k]
            m = re.match(r'\{([PR]):(.*)\}$', p)
            if m:
                kind, pre = m.group(1), m.group(2)
                nxt = parts[k + 1] if k + 1 < len(parts) else ''
                x = wen(st, pre)
                if kind == 'R':
                    x = max(0.0, x - wzh(st, nxt) - MARGIN)
                res += '<pos=%.2fem>' % x; cursor = x
            else:
                if p:
                    w = wzh(st, p)
                    nxt_icon = [s for s in gap_starts if s > cursor + 0.01]
                    if nxt_icon and cursor + w > nxt_icon[0] - MARGIN + 1e-6 and k + 1 < len(parts):
                        problems.append((i, 'segment %r ends %.2fem, icon at %.2fem' % (p, cursor + w, nxt_icon[0])))
                    res += p; cursor += w
            k += 1
        # centred: last visible glyph must end where the English one does (transparent filler)
        if (st['align'] or 1) & 2 and '<pos=' in res:
            w_vis = wen(st, el.rstrip(' '))
            if cursor <= w_vis + 1e-6:
                res += '<pos=%.2fem><alpha=#00>。</alpha>' % (w_vis - K_CJK)
            else:
                problems.append((i, 'centred line too long %.2f > %.2f' % (cursor, w_vis)))
        new_lines.append(res)
    # absolute units: the plugin scales the font size for CJK, so em-based positions land short
    sz = float(st['size'])
    out[i] = re.sub(r'<pos=([\d.]+)em>', lambda m: '<pos=%.2f>' % (float(m.group(1)) * sz), '\\n'.join(new_lines))

json.dump(out, open(os.path.join(work, 'zh', 'zzzz_icon_manual.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
print('manual entries', len(out))
for p in problems: print('PROBLEM', p)
