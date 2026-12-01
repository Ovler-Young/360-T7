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

HOTPLUG = 'etc/hotplug.d/net/30-wifi-flowtable'
NLBWMON_DEFAULTS = 'etc/uci-defaults/99z-nlbwmon-storage'
NLBWMON_KEEP = 'lib/upgrade/keep.d/nlbwmon'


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
        for script in (HOTPLUG, NLBWMON_DEFAULTS):
            subprocess.run(['sh', '-n', str(self.files / script)], check=True)

    def test_workflow_checks_every_generated_file_in_the_rootfs(self):
        generated = {path.relative_to(self.files).as_posix()
                     for path in self.files.rglob('*') if path.is_file()}
        self.assertEqual(generated, {HOTPLUG, NLBWMON_DEFAULTS, NLBWMON_KEEP})
        loop = re.search(r'for overlay in ([^;]+); do', WORKFLOW)[1].split()
        self.assertEqual(set(loop), generated)
        self.assertIn(f'unsquashfs -lls "$rootfs" {HOTPLUG}', WORKFLOW)

    def test_nlbwmon_and_its_luci_app_replace_wrtbwmon(self):
        config = (ROOT / '2512-360t7.config').read_text().splitlines()
        for package in ('nlbwmon', 'luci-app-nlbwmon', 'luci-i18n-nlbwmon-zh-cn'):
            self.assertIn(f'CONFIG_PACKAGE_{package}=y', config)
        self.assertFalse([line for line in config if 'wrtbwmon' in line])
        self.assertFalse((ROOT / 'packages/wrtbwmon').exists())


if __name__ == '__main__':
    unittest.main()
