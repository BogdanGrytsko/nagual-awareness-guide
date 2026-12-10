"""VTT -> private-calls/ transcript + by-minute copy, with names aliased and agreed redactions applied.

Usage: python -I scripts/process_call.py <in.vtt> <out-stem>
       (stem e.g. private-calls/call-73-2026-09-05-5of8)

The alias table is order-sensitive. Keep it in sync with private-calls/README.md. After each new
call, grep the output for capitalised words that are not in the table, and screen it for family
medical details, third parties' finances, and anything legally sensitive before committing.
"""
import re
import subprocess
import sys
import pathlib

B = r'\b'
NL = r'(\n\[[\d:]+\] )'  # a caption line break, so phrases split across lines can be matched

ALIASES = [
    # call 82 (Whisper): garbles that must be fixed before the generic name rules below run
    (r"Helen Harty", 'hale and hearty'),
    (r"David Ike" + B, 'Reverend Ike'),
    # fenn (Steen) and his caption garbles; "Steam" only where it is used as his name
    (B + r"(?:St[e]+n|Sten|Stein|Stin|Stina|Stain|Sting|Stig|Yestine|stin)" + B, '[fenn]'),
    (B + r"Ste(?='s|,|\. Can)", '[fenn]'),
    (B + r"St\.?(?= has| What| How| Rock)", '[fenn]'),
    (r"(?<=go to )Steam" + B + r"|(?<=switch to )[Ss]team" + B, '[fenn]'),
    (B + r"Tim\?", '[fenn]?'),
    (r"(?<=to )steam" + B + r"(?=[?.,])|(?<=still )steam" + B, '[fenn]'),
    (r"(?<=[Mm]y name is )Dane" + B, '[fenn]'),
    # "latte" is a caption garble of Lottie, fenn's partner (call 75 also has the name spelled out)
    (r"(?<=my )latte" + B + r"|(?<=with )latte" + B + r"|(?<=and uh )latte" + B + r"|" + B + r"L's father",
     "[fenn's partner]"),
    (NL + r"latte(?=\. Those)", r"\1[fenn's partner]"),
    # fenn's employer is a quasi-identifier; the name can be split across caption lines
    (r"(?i)politically" + NL + r"incorrect(?: tours| to us)?(?!,)", r"[employer]\1"),
    (r"(?i)" + B + r"politically incorrect(?: tours| to us)?", '[employer]'),
    # yar's wife and her caption garbles
    (B + r"(?:(?:O|Oo|Ho|A|E)lena|[AE]lona|Oena|Oina|Helen(?: K)?)" + B, "[yar's wife]"),
    (B + r"Lena" + B + r"(?= on the streets)", "[yar's wife]"),
    (r"(?<=with )Elon" + B + r"|" + B + r"Elon(?= and I)", "[yar's wife]"),
    (B + r"a loaner" + B + r"|" + B + r"the lona" + B, "[yar's wife]"),
    # yar's wife's profession is identifying
    (r"wealth" + NL + r"management", r"[adviser]\1"),
    (B + r"wealth manag(?:ement coach(?:es)?|ers?|ement)" + B, '[adviser]'),
    # private third parties
    (B + r"(?:Lena|Mariana|Lola)" + B, '[a friend]'),
    (B + r"Lottie" + B, "[fenn's partner]"),
    (B + r"Monica" + B, "[a friend's child]"),
    (B + r"(?:Oleg|Jared|Roger|Nigel|Yuri)" + B, '[friend]'),
    (B + r"Leela" + B, "[the teacher's wife]"),
    # apprentices, by the repo's alias table
    (B + r"Hugo" + B, '[dell]'),
    (B + r"(?:Ol[ao]n?du|Olupandu)" + B, '[tove]'),
    (B + r"(?:[CS]ila|Seila)" + B, '[wren]'),
    (B + r"(?:[Aa]s?saia?s|As?saya|Assayiah|Assa|Asa|Georg)" + B + r"|(?<=what )Isaiah" + B, '[holt]'),
    (B + r"(?:Leo|Ben)" + B, '[rook]'),
    (B + r"(?:Derwen|Darwin)" + B + r"|(?<=like )Dar" + B, '[vela]'),
    (B + r"Ilona" + B, '[sable]'),
    (B + r"(?:Jules|Jewels)" + B, '[kesh?]'),
    (B + r"Sophie" + B, "[tove's daughter]"),
    (B + r"(?:Avianna|Aviana|Ariana)" + B, '[isla]'),
    (B + r"Magnus" + B, '[a colleague]'),
    # call 79: other apprentices named in passing; "at Kate" is a garble of "ate"; "St." = fenn
    (r"(?<=what )Asia(?= called)", '[name]'),
    (B + r"Wolverina" + B, '[name]'),
    (B + r"May and Dan" + B, '[name] and [name]'),
    (r"at Kate" + B, 'ate'),
    (r"having her panic attack", 'having [redacted: medical episode]'),
    (r"(?<=\] )St\.(?= Did you notice)", '[fenn].'),
    # call 80: "Ste" before "will be late" = fenn; capitalised "Latte" = fenn's partner; a child's friend
    (B + r"Ste(?= will be late)", '[fenn]'),
    (B + r"Latte" + B, "[fenn's partner]"),
    (r"(?<=my best friend )Athens" + B, '[a friend]'),
    # call 80: fenn's partner's suspected diagnosis; the teacher's commentary stays, the condition does not
    (B + r"(?:multiple MS|MS|multiple" + NL + r"?sclerosis)" + B, '[condition]'),
    # call 81: "Lotte" = fenn's partner; lowercase "steam" and "Steve" here are fenn (capitalised
    # "Steam" in call 81 is the Valve game store and stays); her symptoms come out, the commentary stays
    (B + r"Lotte" + B, "[fenn's partner]"),
    (r"(to see if" + NL + r")steam" + B, r"\1[fenn]"),
    (r"(?<=an opinion )Steve" + B, '[fenn]'),
    (r"Slow nervous system" + NL + r"well living system degradation", r"[redacted: medical]\1[redacted: medical]"),
    # call 82 (Whisper transcript): fenn's partner as "Lodis'"/"lot"/"lotte"; "Steam" = fenn;
    # "Jaar's"/"Jah's old" son = yar's son; "Nawal" = Nagual; her symptoms and risk factors come out
    (B + r"Lodis'", "[fenn's partner]'s"),
    (r"(?i)" + B + r"lotte" + B, "[fenn's partner]"),
    (r"(?<=\] )lot(?= is saying)|(?<=pounds to )lot" + B, "[fenn's partner]"),
    (B + r"Steam(?=, what's been happening)", '[fenn]'),
    (r"(?:50 year old )?(?:Jaar's|Jah's old) son", lambda m: m[0].replace("Jaar's son", "[yar's son]").replace("Jah's old son", "[yar's son]")),
    (B + r"Nawal" + B, 'Nagual'),
    (r"what she feels in her legs", 'what she feels [redacted: symptom]'),
    (r"her legs will", 'her [redacted: symptom] will'),
    (B + r"tingling" + B, '[symptom]'),
    (r"\[symptom\] in my legs", '[symptom]'),
    (r"happening in my legs", 'happening [redacted: symptom]'),
    (r"(out of your" + NL + r")legs\.", r"\1[redacted: symptom]."),
    (r"It's risk factors\. She's living in countries" + NL + r"devoid of sunlight and smoking\.", r"[redacted: risk factors]\1[redacted]."),
    (r"She's got a progressive disease\.", "[redacted: fenn's partner - medical]."),
    (r"six hundred thousand pounds", '[amount]'),
    # named in passing, identity not established
    (B + r"(?:Ala|Ela|Ella|Maya|Dwan|Christine|Lona|Lana|Cau|Yara|David|Andy|Justin)" + B, '[name]'),
]

# Per-call redactions agreed with yar on 2026-11-04 (family medical; fenn's money and financial
# details; third parties' finances; legally sensitive money handling). Keyed by call-file prefix.
#   ('block', start, end, label): lines stamped in [start, end] collapse into one label line
#   ('amounts', start, end, label): numbers in lines stamped in [start, end] become the label
REDACTIONS = {
    'call-70-': [('block', '00:54:56', '00:57:38', "[redacted: financial arrangements between the teacher and yar's family]"),
                 ('block', '01:26:29', '01:55:33', "[redacted: yar's wife - body, weight and exercise; another apprentice's weight]"),
                 ('amounts', '00:20:00', '00:24:00', '[amount]')],
    'call-71-': [('block', '01:49:30', '01:56:10', '[redacted: tax and money-handling details]'),
                 ('block', '01:15:40', '01:16:45', "[redacted: financial arrangements between the teacher and yar's family]"),
                 ('block', '01:56:50', '01:57:33', "[redacted: third parties' finances]"),
                 ('amounts', '01:13:00', '02:08:00', '[amount]')],
    'call-73-': [('block', '00:11:07', '00:11:13', '[redacted: family medical]')],
    'call-79-': [('block', '00:01:53', '00:02:07', "[redacted: a third party's medical appointment]"),
                 ('block', '00:34:16', '00:34:27', "[redacted: a third party's private details]"),
                 ('block', '00:48:14', '00:48:21', "[redacted: a third party's private details]"),
                 ('block', '01:12:56', '01:48:44', "[redacted: yar's wife - medical episode and private context]"),
                 ('block', '02:21:12', '02:25:24', "[redacted: yar's wife - medical follow-up]")],
    'call-80-': [('block', '00:06:47', '00:06:52', '[redacted: family medical]'),
                 ('block', '01:39:57', '01:40:05', "[redacted: fenn's partner - medical]"),
                 ('block', '01:26:27', '01:27:39', "[redacted: the teacher's sexual encounter with an unnamed woman, given as an example of spirit at work]"),
                 ('block', '02:46:52', '02:47:17', "[redacted: financial arrangements between the teacher and yar's family]"),
                 ('block', '02:19:24', '02:19:52', '[redacted: family medical]')],
    'call-81-': [('block', '00:44:03', '00:44:26', "[redacted: fenn's partner - medical]"),
                 ('block', '01:12:40', '01:14:29', "[redacted: a visiting acquaintance's health]")],
    'call-82-': [('block', '01:45:33', '01:45:37', "[redacted: fenn's partner - medical]"),
                 ('amounts', '01:53:50', '01:54:12', '[amount]')],
    'call-74-': [('block', '00:33:42', '00:35:16', "[redacted: fenn's personal finances]"),
                 ('block', '00:36:26', '00:36:50', "[redacted: financial arrangements between the teacher and yar's family]"),
                 ('amounts', '00:30:00', '00:44:00', '[amount]')],
}
AMOUNT = re.compile(r'[£€$]?\d[\d,.]*(?:\s?(?:k|K|kroner|krone|corner))?')


def redact(text, rules):
    lines = text.split('\n')
    for kind, start, end, label in rules:
        out, placed = [], False
        for line in lines:
            m = re.match(r'\[(\d\d:\d\d:\d\d)\] ', line)
            inside = bool(m) and start <= m[1] <= end
            if inside and kind == 'block':
                if not placed:
                    out.append(f'[{start}] {label}')
                    placed = True
                continue
            if inside and kind == 'amounts':
                line = line[:len(m[0])] + AMOUNT.sub(label, line[len(m[0]):])
            out.append(line)
        lines = out
    return '\n'.join(lines)


def main():
    vtt, stem = sys.argv[1], sys.argv[2]
    here = pathlib.Path(__file__).parent
    full = stem + '.txt'
    subprocess.run([sys.executable, '-I', str(here / 'clean_vtt.py'), vtt, full], check=True)
    t = open(full, encoding='utf-8').read()
    t = t.replace('&gt;', '>').replace('&amp;', '&').replace('&nbsp;', ' ')
    for pat, rep in ALIASES:
        t = re.sub(pat, rep, t)
    for prefix, rules in REDACTIONS.items():
        if pathlib.Path(stem).name.startswith(prefix):
            t = redact(t, rules)
    open(full, 'w', encoding='utf-8').write(t)
    out, lastm = [], None
    for line in t.splitlines():
        m = re.match(r'\[(\d\d):(\d\d):\d\d\] (.*)', line)
        if not m:
            continue
        if (m[1], m[2]) != lastm:
            out.append('\n[' + m[1] + ':' + m[2] + '] ')
            lastm = (m[1], m[2])
        out.append(m[3] + ' ')
    open(stem + '-by-minute.txt', 'w', encoding='utf-8').write(''.join(out).lstrip('\n') + '\n')


if __name__ == '__main__':
    main()
