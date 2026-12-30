# A first install, the way someone who downloads Hatch goes through it: Windows' warning, every page of the
# installer, the first start, and removing it again; then the same for a user who is not an administrator. Every
# window and question that shows up is written down and photographed.
# With an older installer as well, it also puts the new one over the old and checks the saved servers are still there.
# For a throwaway machine only (it installs programs and adds a Windows user): python tests/windows_install.py <setup.exe> [<older setup.exe>]
import ctypes, os, pathlib, secrets, shutil, subprocess, sys, tempfile, time
from ctypes import wintypes as W
sys.path = [p for p in sys.path if pathlib.Path(p or '.').resolve() != pathlib.Path(__file__).resolve().parent]
from PIL import ImageGrab
from pywinauto import Application, Desktop
import winreg

setup = pathlib.Path(sys.argv[1]).resolve()
out = pathlib.Path(os.environ.get('SHOTS', 'shots')).resolve(); out.mkdir(parents=True, exist_ok=True)
CNT = fails = 0

def ok(name, good, detail=''):
    global CNT, fails
    CNT += 1; fails += not good
    print(('ok   ' if good else 'FAIL ') + name, '' if good else str(detail)[:900], flush=True)

def note(name, detail=''): print('NOTE ' + name, detail, flush=True)

def until(f, s=30):
    end = time.time() + s
    while time.time() < end:
        try:
            if f(): return True
        except Exception: pass
        time.sleep(.3)
    return False

shot_n = [0]
def shot(name):
    time.sleep(.8); shot_n[0] += 1
    ImageGrab.grab().save(out / f'{shot_n[0]:02d}-{name}.png', optimize=True)

def ps(script, **env):
    return subprocess.run(['powershell', '-NoProfile', '-NonInteractive', '-Command', script], capture_output=True, text=True,
                          env={k: v for k, v in dict(os.environ, **env).items() if k.upper() != 'PSMODULEPATH'})   # Windows PowerShell finds its own modules

u = ctypes.windll.user32; u.SetProcessDPIAware()
class MI(ctypes.Structure): _fields_ = [('dx', W.LONG), ('dy', W.LONG), ('mouseData', W.DWORD), ('dwFlags', W.DWORD), ('time', W.DWORD), ('extra', ctypes.c_void_p)]
class INPUT(ctypes.Structure): _fields_ = [('type', W.DWORD), ('mi', MI)]
def front(h):
    # The runner's own console sits on the desktop. A mouse "move" of nothing lets this process bring a window forward.
    move = INPUT(0, MI(0, 0, 0, 0x0001, 0, None)); u.SendInput(1, ctypes.byref(move), ctypes.sizeof(INPUT)); u.SetForegroundWindow(h); time.sleep(.5)
SW, SH = u.GetSystemMetrics(0), u.GetSystemMetrics(1)

def windows():
    """Every visible window with a title."""
    found = {}
    @ctypes.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
    def each(h, _):
        if u.IsWindowVisible(h):
            b = ctypes.create_unicode_buffer(300); u.GetWindowTextW(h, b, 300)
            if b.value: found[h] = b.value
        return True
    u.EnumWindows(each, 0); return found
def titled(part): return [h for h, t in windows().items() if part in t]

def running(image): return image.lower() in subprocess.run(['tasklist', '/FI', f'IMAGENAME eq {image}'], capture_output=True, text=True).stdout.lower()

def asked():
    """Windows' own questions: an administrator prompt, a firewall alert, a request for a password."""
    seen = [n for n in ('consent.exe', 'CredentialUIBroker.exe') if running(n)]
    return seen + [t for t in windows().values() if any(x in t for x in ('Firewall', 'Security Alert', 'Windows Security', 'User Account Control'))]

def firewall_rules():
    return ps("(Get-NetFirewallApplicationFilter | Where-Object { $_.Program -like '*hatch*' } | Measure-Object).Count").stdout.strip()

def uninstall_entry():
    key = r'Software\Microsoft\Windows\CurrentVersion\Uninstall\Hatch'
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as k:
            return {n: winreg.QueryValueEx(k, n)[0] for n in ('UninstallString', 'DisplayName', 'DisplayVersion', 'Publisher', 'InstallLocation')}
    except OSError: return None

def walk(title, name):
    """Goes through an installer's pages with its own main button, writing down what each page says and offers."""
    pages, last = [], None
    end = time.time() + 180
    while time.time() < end:
        hs = titled(title)
        if not hs:
            if pages: return pages
            time.sleep(.5); continue
        try:
            front(hs[0])
            dlg = Application(backend='win32').connect(handle=hs[0]).window(handle=hs[0])
            kids = [c for c in dlg.descendants() if c.is_visible()]
            text = [c.window_text().strip() for c in kids if c.window_text().strip()]
            go = [c for c in kids if c.class_name() == 'Button' and c.is_enabled() and c.window_text().replace('&', '').strip() in ('Next >', 'Install', 'Finish', 'Uninstall', 'Close', 'OK', 'Yes')]
            if text != last:
                last = text; pages.append(text); shot(f'{name}-page-{len(pages)}'); note(f'{name} page {len(pages)} says', ' | '.join(text)[:700])
            if go: go[0].click_input()
        except Exception as e: note(f'{name}: a page changed while it was read', repr(e)[:200])
        time.sleep(1.5)
    return pages

# ---- the machine before
note('installers given', sys.argv[1:])
if os.environ.get('GITHUB_ACTIONS'): ok('two different installers were given, a new one and an older one', len(sys.argv) == 3 and sys.argv[1] != sys.argv[2], sys.argv[1:])
app_dir = pathlib.Path(os.environ['LOCALAPPDATA']) / 'Hatch'
data_dir = pathlib.Path(os.environ['APPDATA']) / 'SSHClient'
ok('a clean machine: Hatch is not installed', not app_dir.exists() and uninstall_entry() is None, (app_dir.exists(), uninstall_entry()))
note('administrator prompts are switched on (EnableLUA)', ps(r"(Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System').EnableLUA").stdout.strip())
note('WebView2 already on this machine, version', ps(r"(Get-ItemProperty 'HKLM:\SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}').pv").stdout.strip() or 'not found')
rules = firewall_rules(); before = set(windows().values())

# ---- downloaded from the web
web = pathlib.Path(tempfile.mkdtemp()) / setup.name
shutil.copy(setup, web)
with open(str(web) + ':Zone.Identifier', 'w') as f: f.write('[ZoneTransfer]\r\nZoneId=3\r\n')
sig = ps('(Get-AuthenticodeSignature $env:F).Status', F=str(web)).stdout.strip(); note('the installer\'s signature', sig)
subprocess.Popen(['explorer.exe', str(web)])
def blue():
    r, g, b = ImageGrab.grab().getpixel((SW // 2, SH // 2))[:3]; return r < 40 and 80 < g < 140 and b > 160
warned = until(blue, 120); shot('smartscreen')
note('SmartScreen warning shown', warned)
if warned:
    def press(label):
        for w in Desktop(backend='uia').windows():
            for c in w.descendants():
                if c.window_text().strip() == label:
                    c.click_input(); return True
        return False
    more = until(lambda: press('More info'), 40); shot('smartscreen-more-info')
    ran = more and until(lambda: press('Run anyway'), 40)
    ok('the warning can be passed with "More info", then "Run anyway"', ran, ('More info found', more))
    if not ran: subprocess.run(['taskkill', '/F', '/IM', 'smartscreen.exe'], capture_output=True)
if not until(lambda: titled('Hatch Setup'), 40):
    note('the installer did not start from the warning; starting it directly')
    subprocess.Popen([str(setup)])
ok('the installer window opens', until(lambda: titled('Hatch Setup'), 60), windows())
ok('the installer does not ask for an administrator', not asked(), asked())
pages = walk('Hatch Setup', 'install')
ok('the installer finishes with its own buttons', pages and not titled('Hatch Setup'), pages)
ok('Hatch is installed for this user only, with kubectl beside it', (app_dir / 'Hatch.exe').exists() and (app_dir / 'kubectl.exe').exists(), list(app_dir.glob('*')))
entry = uninstall_entry(); ok('Windows lists it under installed apps', entry is not None and entry['DisplayName'] == 'Hatch', entry)
note('installed apps entry', entry)
links = [p for base in (os.environ['APPDATA'], os.environ['USERPROFILE'], os.environ.get('PUBLIC', '')) for p in pathlib.Path(base).glob('**/Hatch.lnk')]
ok('there is a shortcut to start it', links, links); note('shortcuts', [str(p) for p in links])

# ---- the first start
if not running('Hatch.exe'):
    note('the installer did not start the app; starting it')
    subprocess.Popen([str(app_dir / 'Hatch.exe')])
ok('the app window opens at the first start', until(lambda: titled('Hatch'), 90), windows())
time.sleep(8)
for h in titled('Hatch'): front(h)
shot('first-start')
ok('the first start asks for nothing from Windows', not asked(), asked())
extra = [t for t in set(windows().values()) - before if t != 'Hatch']
note('other windows that appeared since the start', extra or 'none')
listen = ps("Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue | Where-Object { (Get-Process -Id $_.OwningProcess).ProcessName -eq 'Hatch' } | ForEach-Object { $_.LocalAddress + ':' + $_.LocalPort }").stdout.split()
ok('the app listens on no network address, so the firewall has nothing to ask', all(x.startswith(('127.', '::1')) for x in listen), listen)
ok('no firewall rule was added', firewall_rules() == rules, (rules, firewall_rules()))
note('the data folder', f'{data_dir} exists={data_dir.exists()} files={[p.name for p in data_dir.glob("*")]}')
note('Credential Manager entries naming Hatch', [x.strip() for x in subprocess.run(['cmdkey', '/list'], capture_output=True, text=True).stdout.splitlines() if 'hatch' in x.lower() or 'sshclient' in x.lower()] or 'none')
subprocess.run(['taskkill', '/F', '/T', '/IM', 'Hatch.exe'], capture_output=True); time.sleep(2)

# ---- removing it, as Settings > Apps would
had = data_dir.exists()
subprocess.Popen(entry['UninstallString'].strip('"') if entry else str(app_dir / 'uninstall.exe'))
upages = walk('Hatch Uninstall', 'uninstall')
ok('the uninstaller finishes with its own buttons', upages and until(lambda: not (app_dir / 'Hatch.exe').exists(), 30), upages)
ok('removing it takes the program, the entry and the shortcuts away', uninstall_entry() is None and not any(p.exists() for p in links), (uninstall_entry(), [str(p) for p in links if p.exists()], list(app_dir.glob('*'))))
ok('the saved servers stay unless asked otherwise', data_dir.exists() == had, (had, data_dir.exists()))

# ---- a newer installer over an older one, with a server saved
if len(sys.argv) > 2:
    import hashlib, openpyxl
    exe = app_dir / 'Hatch.exe'; digest = lambda: hashlib.sha256(exe.read_bytes()).hexdigest()
    def start_and_stop():
        subprocess.Popen([str(exe)]); up = until(lambda: titled('Hatch'), 90); time.sleep(6)
        subprocess.run(['taskkill', '/F', '/T', '/IM', 'Hatch.exe'], capture_output=True); time.sleep(2); return up
    subprocess.run([str(pathlib.Path(sys.argv[2]).resolve()), '/S'], timeout=300)
    ok('the older build installs', until(exe.exists, 60)); old = digest() if exe.exists() else None; start_and_stop()
    book = data_dir / 'hosts.xlsx'; wb = openpyxl.load_workbook(book); head = [c.value for c in wb['Hosts'][1]]
    wb['Hosts'].append([{'id': 'up1', 'name': 'kept-server', 'address': '10.0.0.7', 'port': '22'}.get(h) for h in head]); wb.save(book)
    subprocess.run([str(setup), '/S'], timeout=300); time.sleep(10)
    names = lambda: [str(c.value) for row in openpyxl.load_workbook(book)['Hosts'].iter_rows() for c in row]
    ok('the new build replaces the old one in place', exe.exists() and digest() != old and uninstall_entry() is not None, (exe.exists(), old == (digest() if exe.exists() else None), uninstall_entry()))
    ok('the saved server is still there after the upgrade', 'kept-server' in names(), names()[:40])
    ok('and the upgraded app starts and keeps it', start_and_stop() and 'kept-server' in names(), names()[:40])
    subprocess.run([str(app_dir / 'uninstall.exe'), '/S'], timeout=300); until(lambda: not exe.exists(), 60); time.sleep(3)

# ---- the portable copy: no installer, run from the folder it was unpacked into
src = next(setup.parent.rglob('Hatch-portable'), None)
ok('the download has a portable copy with kubectl beside it', src and (src / 'Hatch.exe').exists() and (src / 'kubectl.exe').exists(), list(setup.parent.rglob('*')))
if src:
    loose = pathlib.Path(tempfile.mkdtemp()) / 'My tools' / 'Hatch-portable'; shutil.copytree(src, loose)
    subprocess.Popen([str(loose / 'Hatch.exe')], cwd=loose)
    ok('the portable copy opens from a folder with a space in its name', until(lambda: titled('Hatch'), 90), windows())
    time.sleep(6); shot('portable-first-start')
    ok('the portable copy asks for nothing and installs nothing', not asked() and uninstall_entry() is None and not app_dir.joinpath('Hatch.exe').exists(), (asked(), uninstall_entry()))
    subprocess.run(['taskkill', '/F', '/T', '/IM', 'Hatch.exe'], capture_output=True); time.sleep(2)

# ---- a user who is not an administrator
public = pathlib.Path(os.environ['PUBLIC']) / setup.name; shutil.copy(setup, public)
pw = 'Aa1!' + secrets.token_urlsafe(18); print(f'::add-mask::{pw}', flush=True)
r = ps(r'''
$ErrorActionPreference = 'Stop'
$sec = ConvertTo-SecureString $env:PW -AsPlainText -Force
New-LocalUser -Name hatchplain -Password $sec | Out-Null
Add-LocalGroupMember -Group Users -Member hatchplain
$cred = New-Object System.Management.Automation.PSCredential('hatchplain', $sec)
$p = Start-Process -FilePath $env:SETUPEXE -ArgumentList '/S' -Credential $cred -LoadUserProfile -WorkingDirectory $env:PUBLIC -Wait -PassThru
"exit=$($p.ExitCode)"
"admin=$([bool](Get-LocalGroupMember -Group Administrators | Where-Object Name -like '*\hatchplain'))"
"installed=$(Test-Path C:\Users\hatchplain\AppData\Local\Hatch\Hatch.exe)"
$q = Start-Process -FilePath C:\Users\hatchplain\AppData\Local\Hatch\uninstall.exe -ArgumentList '/S' -Credential $cred -LoadUserProfile -WorkingDirectory $env:PUBLIC -Wait -PassThru
Start-Sleep 10
"removed=$(-not (Test-Path C:\Users\hatchplain\AppData\Local\Hatch\Hatch.exe))"
''', PW=pw, SETUPEXE=str(public))
note('as a standard user', ' '.join(r.stdout.split()) + ' ' + r.stderr[:500])
ok('a user who is not an administrator can install it', all(x in r.stdout for x in ('exit=0', 'admin=False', 'installed=True')), r.stdout + r.stderr)
ok('and can remove it again', 'removed=True' in r.stdout, r.stdout + r.stderr)
ps('Remove-LocalUser -Name hatchplain -ErrorAction SilentlyContinue')

print(f'\n{CNT} checks, {fails} failed', flush=True)
sys.exit(1 if fails else 0)
