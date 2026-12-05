"""Search the chips' datasheets for anything that would mean firmware, memory or a programming port.

Usage: python3 tools/datasheet_terms.py > docs/logs/<date>/datasheet-term-search.txt
Needs pdftotext (poppler).  Package-drawing and web-page boilerplate ("mold flash", "register and
receive a weekly digest") is counted, not listed.
"""
import os
import re
import subprocess

DS = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'docs', 'datasheets')
CHIPS = ['AP2112K-3.3', 'CD74HC175', 'CD74HC238', 'LM809', 'SN74HC14', 'SN74HC148', 'SN74LVC06A',
         'SN74LVC1G27', 'SN74LVC2G14', 'SN74LVC2G32', 'TMUXHS221', 'TPS2051C', 'USBLC6-2SC6']
TERMS = re.compile(r'firmware|micro-?controller|\bMCU\b|\bCPU\b|EEPROM|\bflash\b|\bOTP\b|non-?volatile|\bNVM\b|'
                   r'\bROM\b|bootloader|JTAG|\bSWD\b|\bI2C\b|I²C|\bSPI\b|SMBus|UART|programm?able|programmed|'
                   r'in-system|state machine|\bregisters?\b|\bmemory\b', re.I)
BOILERPLATE = re.compile(r'(mold|interlead) flash|register and receive|Notifications to register', re.I)

print('Terms searched: ' + TERMS.pattern.replace('\\b', '').replace('|', ', ') + '\n')
for name in CHIPS:
    text = subprocess.run(['pdftotext', '-layout', os.path.join(DS, name + '.pdf'), '-'],
                          capture_output=True, text=True, check=True).stdout
    hits = [(n, re.sub(r'\s+', ' ', line).strip()) for n, line in enumerate(text.splitlines(), 1)
            if TERMS.search(line)]
    shown = [(n, line) for n, line in hits if not BOILERPLATE.search(line)]
    print('%s: %d to read, %d boilerplate' % (name, len(shown), len(hits) - len(shown)))
    for n, line in shown:
        print('    line %d: %s' % (n, line[:170]))
