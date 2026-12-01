"""Run the 25.12 files/ overlay step offline and check what it puts into the image."""

import pathlib
import re
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SCRIPT_TEXT = (ROOT / '2512-diy-part2.sh').read_text()
WORKFLOW = (ROOT / '.github/workflows/build25.12-360t7.yml').read_text()
OVERLAY_FUNCTION = re.search(r'^write_image_overlay\(\) \{\n.*?^\}\n', SCRIPT_TEXT, re.MULTILINE | re.DOTALL)[0]
CHECK_FUNCTION = re.search(r'^check_tailscale_init\(\) \{\n.*?^\}\n', SCRIPT_TEXT, re.MULTILINE | re.DOTALL)[0]

HOTPLUG = 'etc/hotplug.d/net/30-wifi-flowtable'
NLBWMON_DEFAULTS = 'etc/uci-defaults/99z-nlbwmon-storage'
NLBWMON_KEEP = 'lib/upgrade/keep.d/nlbwmon'
LOGFILTER = 'usr/libexec/tailscaled-logfilter'
APK_HOOK = 'etc/apk/commit_hooks.d/tailscale-logfilter'
TAILSCALE_DEFAULTS = 'etc/uci-defaults/99z-tailscale-logfilter'
PACKAGE_COMMAND = '  procd_set_param command /usr/sbin/tailscaled'
FILTERED_COMMAND = '  procd_set_param command /usr/libexec/tailscaled-logfilter /usr/sbin/tailscaled'


class ImageOverlayTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.build = pathlib.Path(directory.name)
        subprocess.run(['bash', '-e', '-o', 'pipefail', '-c',
                        OVERLAY_FUNCTION + 'write_image_overlay\n'],
                       cwd=self.build, check=True)
        self.files = self.build / 'files'

    def test_overlay_writes_wifi_hotplug_and_nlbwmon_defaults(self):
        hotplug = self.files / HOTPLUG
        self.assertEqual(hotplug.stat().st_mode & 0o777, 0o755)
        self.assertIn('nft list flowtable inet fw4 ft', hotplug.read_text())
        self.assertIn('fw4 -q reload', hotplug.read_text())
        defaults = (self.files / NLBWMON_DEFAULTS).read_text()
        self.assertIn('database_directory=/etc/nlbwmon', defaults)
        self.assertIn('commit_interval=1h', defaults)
        self.assertIn('local_network=lan', defaults)
        self.assertEqual((self.files / NLBWMON_KEEP).read_text(), '/etc/nlbwmon/\n')
        for script in (HOTPLUG, NLBWMON_DEFAULTS, LOGFILTER, APK_HOOK, TAILSCALE_DEFAULTS):
            self.assertEqual((self.files / script).stat().st_mode & 0o777, 0o755)
            subprocess.run(['sh', '-n', str(self.files / script)], check=True)

    def test_log_filter_drops_only_route_monitor_lines(self):
        program = re.search(r"^awk '([^']+)'", (self.files / LOGFILTER).read_text(), re.MULTILINE)[1]
        route_lines = [
            '2026/12/01 01:20:31 monitor: RTM_NEWROUTE: src=, dst=2001:db8::5/128, gw=, outif=7, table=254',
            '2026/12/01 01:20:32 monitor: RTM_DELROUTE: src=, dst=2001:db8::5/128, gw=, outif=7, table=254',
        ]
        kept_lines = [
            '2026/12/01 01:20:33 monitor: RTM_NEWADDR: src=2001:db8::1/64, dst=, gw=, outif=7, table=0',
            '2026/12/01 01:20:34 LinkChange: major, rebinding',
            '2026/12/01 01:20:35 magicsock: derp-1 connected; connGen=1',
            'route RTM_NEWROUTE without the monitor prefix',
        ]
        output = subprocess.run(['awk', program], input='\n'.join(route_lines + kept_lines) + '\n',
                                capture_output=True, text=True, check=True).stdout
        self.assertEqual(output.splitlines(), kept_lines)

    def run_apk_hook(self, init_command, stage, service=''):
        """Run the generated apk hook on a fake init script with a fake procd service list.

        Returns the init's command line, the init calls and the log lines.
        """
        work = pathlib.Path(tempfile.mkdtemp(dir=self.build))
        filter_path = str(self.files / LOGFILTER)
        init = work / 'tailscale'
        init.write_text('#!/bin/sh\necho "$1" >> "${0%/*}/calls"\nexit 0\n'
                        + init_command.replace('/usr/libexec/tailscaled-logfilter', filter_path) + '\n')
        init.chmod(0o755)
        fakes = {'logger': 'echo "$*" >> "${0%/*}/log"',
                 'ubus': f"printf '%s\\n' '{service.replace('/usr/libexec/tailscaled-logfilter', filter_path)}'"}
        for name, body in fakes.items():
            (work / name).write_text(f'#!/bin/sh\n{body}\n')
            (work / name).chmod(0o755)
        hook = (self.files / APK_HOOK).read_text()
        hook = hook.replace('init=/etc/init.d/tailscale', f'init={init}')
        hook = hook.replace('filter=/usr/libexec/tailscaled-logfilter', f'filter={filter_path}')
        subprocess.run(['sh', '-c', hook, 'hook', stage], check=True, env={'PATH': f'{work}:/usr/bin:/bin'})
        command = init.read_text().splitlines()[-1].replace(filter_path, '/usr/libexec/tailscaled-logfilter')
        calls, log = ((work / name).read_text() if (work / name).exists() else '' for name in ('calls', 'log'))
        return command, calls, log

    def test_apk_hook_takes_the_filter_out_for_a_transaction_and_puts_it_back(self):
        self.assertEqual(self.run_apk_hook(FILTERED_COMMAND, 'pre-commit'), (PACKAGE_COMMAND, '', ''))
        self.assertEqual(self.run_apk_hook(PACKAGE_COMMAND, 'pre-commit'), (PACKAGE_COMMAND, '', ''))
        # First boot, or tailscale stopped: no procd service to restart.
        self.assertEqual(self.run_apk_hook(PACKAGE_COMMAND, 'post-commit'), (FILTERED_COMMAND, '', ''))

    def test_apk_hook_restarts_tailscaled_only_when_it_runs_without_the_filter(self):
        unfiltered = '"command": [ "/usr/sbin/tailscaled", "--port", "41641" ]'
        filtered = '"command": [ "/usr/libexec/tailscaled-logfilter", "/usr/sbin/tailscaled", "--port", "41641" ]'
        self.assertEqual(self.run_apk_hook(PACKAGE_COMMAND, 'post-commit', unfiltered),
                         (FILTERED_COMMAND, 'restart\n', ''))
        self.assertEqual(self.run_apk_hook(PACKAGE_COMMAND, 'post-commit', filtered), (FILTERED_COMMAND, '', ''))

    def test_apk_hook_logs_an_unknown_init_script_and_leaves_it(self):
        unknown = '  procd_set_param command /usr/bin/tailscaled'
        command, calls, log = self.run_apk_hook(unknown, 'post-commit')
        self.assertEqual((command, calls), (unknown, ''))
        self.assertIn('no known tailscaled command line', log)

    def test_build_requires_the_init_line_the_hook_edits(self):
        init = self.build / 'feeds/packages/net/tailscale/files/tailscale.init'
        init.parent.mkdir(parents=True)
        check = ['bash', '-e', '-c', CHECK_FUNCTION + 'check_tailscale_init\n']
        init.write_text(f'start_service() {{\n  procd_open_instance\n{PACKAGE_COMMAND}\n}}\n')
        subprocess.run(check, cwd=self.build, check=True)
        for changed in (FILTERED_COMMAND, f'{PACKAGE_COMMAND}\n{PACKAGE_COMMAND}'):
            init.write_text(f'{changed}\n')
            result = subprocess.run(check, check=False, cwd=self.build, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('Unexpected tailscaled command line', result.stderr)

    def test_workflow_checks_every_generated_file_in_the_rootfs(self):
        generated = {path.relative_to(self.files).as_posix()
                     for path in self.files.rglob('*') if path.is_file()}
        self.assertEqual(generated, {HOTPLUG, NLBWMON_DEFAULTS, NLBWMON_KEEP, LOGFILTER, APK_HOOK, TAILSCALE_DEFAULTS})
        loop = re.search(r'for overlay in ([^;]+); do', WORKFLOW)[1].split()
        self.assertEqual(set(loop), generated)
        executables = re.search(r'for script in ([^;]+); do', WORKFLOW)[1].split()
        self.assertEqual(set(executables), {HOTPLUG, LOGFILTER, APK_HOOK})

    def test_nlbwmon_and_its_luci_app_replace_wrtbwmon(self):
        config = (ROOT / '2512-360t7.config').read_text().splitlines()
        for package in ('nlbwmon', 'luci-app-nlbwmon', 'luci-i18n-nlbwmon-zh-cn'):
            self.assertIn(f'CONFIG_PACKAGE_{package}=y', config)
        self.assertFalse([line for line in config if 'wrtbwmon' in line])
        self.assertFalse((ROOT / 'packages/wrtbwmon').exists())


if __name__ == '__main__':
    unittest.main()
