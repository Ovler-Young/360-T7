import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SCRIPT_TEXT = (ROOT / '2512-diy-part2.sh').read_text()
PATCH = SCRIPT_TEXT.split("<<'PY_360T7_LAYOUT'\n", 1)[1].split('\nPY_360T7_LAYOUT', 1)[0]

DTS = """\
/ {
	compatible = "qihoo,360t7", "mediatek,mt7981";
	model = "Qihoo 360T7";
};

&spi0 {
	partitions {
	partition@580000 {
		compatible = "linux,ubi";
		reg = <0x580000 0x6c00000>;
		label = "ubi";

		volumes {
			ubi_rootdisk: ubi-volume-fit {
				volname = "fit";
			};
		};
	};
	};
};
"""

MK = """\
define Device/qihoo_360t7
  DEVICE_MODEL := 360T7
  DEVICE_DTS := mt7981b-qihoo-360t7
  $(call Device/qihoo_360t7-common)
  ARTIFACT/bl31-uboot.fip := mt7981-bl31-uboot qihoo_360t7
  ARTIFACT/preloader.bin  := mt7981-bl2 spim-nand-ddr3-1866
endef
"""

PLATFORM = """\
platform_do_upgrade() {
	case "$board" in
	qihoo,360t7|\\
	xiaomi,mi-router-ax3000t)
		;;
	esac
}

platform_check_image() {
	case "$board" in
	qihoo,360t7|\\
	xiaomi,mi-router-ax3000t)
		;;
	esac
}
"""

FILES = {
    "target/linux/mediatek/dts/mt7981b-qihoo-360t7.dts": DTS,
    "target/linux/mediatek/image/filogic.mk": MK,
    "target/linux/mediatek/filogic/base-files/lib/upgrade/platform.sh": PLATFORM,
}


def run_patch(tree):
    return subprocess.run([sys.executable, "-I", "-c", PATCH], cwd=tree,
                          capture_output=True, text=True)


def make_tree(base, overrides=None):
    tree = pathlib.Path(base)
    for rel, text in {**FILES, **(overrides or {})}.items():
        path = tree / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    return tree


class StockLayoutPatchTests(unittest.TestCase):
    def test_patch_turns_fit_layout_into_stock_layout(self):
        with tempfile.TemporaryDirectory() as base:
            tree = make_tree(base)
            result = run_patch(tree)
            self.assertEqual(result.returncode, 0, result.stderr)
            dts = (tree / "target/linux/mediatek/dts/mt7981b-qihoo-360t7.dts").read_text()
            self.assertIn("mediatek,nmbm;", dts)
            self.assertIn("mediatek,bmt-max-ratio = <1>;", dts)
            self.assertIn("mediatek,bmt-max-reserved-blocks = <64>;", dts)
            self.assertIn("/delete-property/ rootdisk;", dts)
            self.assertNotIn('volname = "fit"', dts)
            self.assertNotIn("linux,ubi", dts)
            mk = (tree / "target/linux/mediatek/image/filogic.mk").read_text()
            self.assertIn("IMAGE/sysupgrade.bin := sysupgrade-tar | append-metadata", mk)
            self.assertNotIn("bl31-uboot.fip", mk)
            platform = (tree / "target/linux/mediatek/filogic/base-files/lib/upgrade/platform.sh").read_text()
            self.assertNotIn("qihoo,360t7", platform)
            self.assertEqual(platform.count("xiaomi,mi-router-ax3000t)"), 2)

    def test_patch_fails_when_an_upstream_definition_changes(self):
        for rel, old, new in (
            ("target/linux/mediatek/dts/mt7981b-qihoo-360t7.dts", 'volname = "fit"', 'volname = "fit2"'),
            ("target/linux/mediatek/image/filogic.mk", "ARTIFACT/preloader.bin", "ARTIFACT/preloader2.bin"),
            ("target/linux/mediatek/filogic/base-files/lib/upgrade/platform.sh", "\tqihoo,360t7|\\\n", ""),
        ):
            with self.subTest(file=rel), tempfile.TemporaryDirectory() as base:
                tree = make_tree(base, {rel: FILES[rel].replace(old, new)})
                result = run_patch(tree)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("Unexpected upstream 360T7 definition", result.stderr)

    def test_platform_patch_requires_both_upgrade_functions(self):
        # Only one of the two case lists mentions the board: the count check must reject it.
        one = PLATFORM.replace("\tqihoo,360t7|\\\n", "", 1)
        with tempfile.TemporaryDirectory() as base:
            tree = make_tree(base, {"target/linux/mediatek/filogic/base-files/lib/upgrade/platform.sh": one})
            result = run_patch(tree)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("platform.sh", result.stderr)


if __name__ == "__main__":
    unittest.main()
