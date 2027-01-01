"""Unit tests for SHCHV 2.4" SPI TFT display and touch helpers in install_raspi.sh."""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from dragonfly.core import usb_gadget


REPO_ROOT = Path(__file__).resolve().parent.parent
INSTALLER_PATH = REPO_ROOT / "installers" / "install_raspi.sh"


def run_installer_func(bash_snippet: str, env_overrides=None) -> subprocess.CompletedProcess:
    """Sources installers/install_raspi.sh in a clean bash subshell and runs a snippet."""
    env = os.environ.copy()
    if env_overrides:
        env.update(env_overrides)
    script = f'set -e\nsource "{INSTALLER_PATH}"\n{bash_snippet}\n'
    return subprocess.run(
        ["bash", "-c", script],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )


class InstallerSyntaxTest(unittest.TestCase):
    def test_bash_syntax_is_valid(self):
        result = subprocess.run(
            ["bash", "-n", str(INSTALLER_PATH)],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, msg=result.stderr)


class BootConfigManagementTest(unittest.TestCase):
    def test_apply_under_existing_all_section_with_default_rotation(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            cfg = Path(tmpdir) / "config.txt"
            cfg.write_text(
                "# Stock Raspberry Pi OS Trixie config\n"
                "dtoverlay=vc4-kms-v3d\n"
                "\n"
                "[pi5]\n"
                "dtoverlay=nospi10\n"
                "\n"
                "[all]\n",
                encoding="utf-8",
            )

            res = run_installer_func(f'apply_tft_config_block "{cfg}"')
            self.assertEqual(res.returncode, 0, msg=res.stderr)

            content = cfg.read_text(encoding="utf-8")
            lines = content.splitlines()
            self.assertEqual(content.count("[all]"), 1)
            self.assertIn('# >>> DragonFly TFT Display (SHCHV 2.4" SPI) >>>', content)
            self.assertIn("dtparam=spi=on", content)
            self.assertIn("dtoverlay=fbtft,spi0-0,ili9340,bgr", content)
            self.assertIn("dtparam=reset_pin=27,dc_pin=22,rotate=270", content)
            self.assertIn("dtparam=speed=32000000,fps=30,txbuflen=32768", content)
            self.assertIn("dtoverlay=ads7846,cs=1,penirq=17,penirq_pull=2", content)
            self.assertIn("dtparam=speed=2000000,xohms=60,pmax=255", content)
            self.assertIn("# <<< DragonFly TFT Display <<<", content)

            # Explicit dtoverlay= resets must bracket the block to isolate dtparam scope
            spi_idx = lines.index("dtparam=spi=on")
            self.assertEqual(lines[spi_idx - 1], "dtoverlay=")
            end_idx = lines.index("# <<< DragonFly TFT Display <<<")
            self.assertEqual(lines[end_idx - 1], "dtoverlay=")

            # Every generated directive line must stay well under RPi firmware's 98-char limit
            for line in lines:
                if line.startswith(("dtoverlay=", "dtparam=")):
                    self.assertLessEqual(len(line), 80, msg=f"Line too long: {line}")

            backup = Path(f"{cfg}.dragonfly-tft.bak")
            self.assertTrue(backup.exists())
            self.assertNotIn("dtoverlay=fbtft", backup.read_text(encoding="utf-8"))

    def test_apply_appends_all_header_when_file_ends_in_conditional_section(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            cfg = Path(tmpdir) / "config.txt"
            cfg.write_text(
                "dtoverlay=vc4-kms-v3d\n"
                "[pi5]\n"
                "dtoverlay=nospi10\n",
                encoding="utf-8",
            )

            res = run_installer_func(f'apply_tft_config_block "{cfg}" 270')
            self.assertEqual(res.returncode, 0, msg=res.stderr)

            content = cfg.read_text(encoding="utf-8")
            all_idx = content.index("[all]")
            tft_idx = content.index("dtoverlay=fbtft")
            self.assertLess(all_idx, tft_idx)

    def test_apply_is_idempotent_when_changing_rotation(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            cfg = Path(tmpdir) / "config.txt"
            cfg.write_text("[all]\n", encoding="utf-8")

            res1 = run_installer_func(f'apply_tft_config_block "{cfg}" 270')
            self.assertEqual(res1.returncode, 0, msg=res1.stderr)
            res2 = run_installer_func(f'apply_tft_config_block "{cfg}" 90')
            self.assertEqual(res2.returncode, 0, msg=res2.stderr)

            content = cfg.read_text(encoding="utf-8")
            self.assertEqual(content.count("dtoverlay=fbtft"), 1)
            self.assertEqual(content.count("dtoverlay=ads7846"), 1)
            self.assertIn("rotate=90", content)
            self.assertNotIn("rotate=270", content)

    def test_coexistence_with_usb_gadget_set_dr_mode_and_clean_removal(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            cfg = Path(tmpdir) / "config.txt"
            cfg.write_text("dtoverlay=vc4-kms-v3d\n[pi5]\ndtoverlay=nospi10\n", encoding="utf-8")

            # usb_gadget.set_dr_mode first must not trap dwc2 under [pi5]
            with mock.patch.object(usb_gadget, "_config_txt_path", return_value=str(cfg)):
                self.assertTrue(usb_gadget.set_dr_mode("peripheral"))

            after_gadget = cfg.read_text(encoding="utf-8")
            self.assertLess(after_gadget.index("[all]"), after_gadget.index("dtoverlay=dwc2,dr_mode=peripheral"))

            # Applying TFT block afterwards reuses [all] and isolates dtparam=spi=on
            res = run_installer_func(f'apply_tft_config_block "{cfg}" 270')
            self.assertEqual(res.returncode, 0, msg=res.stderr)

            with mock.patch.object(usb_gadget, "_config_txt_path", return_value=str(cfg)):
                self.assertTrue(usb_gadget.set_dr_mode("host"))

            content = cfg.read_text(encoding="utf-8")
            self.assertEqual(content.count("[all]"), 1)
            self.assertIn("dtoverlay=fbtft,spi0-0,ili9340", content)
            self.assertIn("dtoverlay=ads7846,cs=1,penirq=17", content)
            self.assertIn("dtoverlay=dwc2,dr_mode=host", content)

            res_rm = run_installer_func(f'remove_tft_config_block "{cfg}"')
            self.assertEqual(res_rm.returncode, 0, msg=res_rm.stderr)

            cleaned = cfg.read_text(encoding="utf-8")
            self.assertNotIn("DragonFly TFT Display", cleaned)
            self.assertNotIn("dtoverlay=fbtft", cleaned)
            self.assertNotIn("dtoverlay=ads7846", cleaned)
            self.assertIn("dtoverlay=vc4-kms-v3d", cleaned)
            self.assertIn("dtoverlay=dwc2,dr_mode=host", cleaned)


class DisplayDetectionAndFbdevTest(unittest.TestCase):
    def test_has_tft_overlay_configured_distinguishes_tft_vs_hdmi(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            empty_dt = Path(tmpdir) / "dt"
            empty_fb = Path(tmpdir) / "fb"
            empty_dt.mkdir()
            empty_fb.mkdir()

            cfg_hdmi = Path(tmpdir) / "config_hdmi.txt"
            cfg_hdmi.write_text("dtoverlay=vc4-kms-v3d\n#dtoverlay=fbtft,spi0-0,ili9340\n", encoding="utf-8")
            res_hdmi = run_installer_func(
                f'if has_tft_overlay_configured "{cfg_hdmi}" "{empty_dt}" "{empty_fb}"; then echo YES; else echo NO; fi'
            )
            self.assertEqual(res_hdmi.returncode, 0, msg=res_hdmi.stderr)
            self.assertEqual(res_hdmi.stdout.strip(), "NO")

            cfg_tft = Path(tmpdir) / "config_tft.txt"
            cfg_tft.write_text("[all]\ndtoverlay=fbtft,spi0-0,ili9340,bgr\n", encoding="utf-8")
            res_tft = run_installer_func(
                f'if has_tft_overlay_configured "{cfg_tft}" "{empty_dt}" "{empty_fb}"; then echo YES; else echo NO; fi'
            )
            self.assertEqual(res_tft.returncode, 0, msg=res_tft.stderr)
            self.assertEqual(res_tft.stdout.strip(), "YES")

    def test_write_fbdev_conf_detects_active_fb_or_falls_back(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fb_root = Path(tmpdir) / "graphics"
            (fb_root / "fb0").mkdir(parents=True)
            (fb_root / "fb0" / "name").write_text("fb_ili9340\n", encoding="utf-8")
            conf = Path(tmpdir) / "99-fbdev.conf"

            res = run_installer_func(f'write_fbdev_conf "{conf}" "{fb_root}"')
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            self.assertIn('Option "fbdev" "/dev/fb0"', conf.read_text(encoding="utf-8"))

            # Fallback to /dev/fb1 when TFT framebuffer is not registered yet (pre-reboot)
            empty_fb = Path(tmpdir) / "empty_fb"
            empty_fb.mkdir()
            conf_fallback = Path(tmpdir) / "99-fbdev-fallback.conf"
            res_fb = run_installer_func(f'write_fbdev_conf "{conf_fallback}" "{empty_fb}"')
            self.assertEqual(res_fb.returncode, 0, msg=res_fb.stderr)
            self.assertIn('Option "fbdev" "/dev/fb1"', conf_fallback.read_text(encoding="utf-8"))


class TouchCalibrationHelpersTest(unittest.TestCase):
    def test_write_touch_calibration_conf_binds_evdev_for_ads7846(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            conf = Path(tmpdir) / "99-dragonfly-touch.conf"
            res = run_installer_func(
                f'defaults=$(touch_defaults_for_rotation 270)\n'
                f'write_touch_calibration_conf "{conf}" "${{defaults%|*}}" "${{defaults#*|}}"\n'
            )
            self.assertEqual(res.returncode, 0, msg=res.stderr)

            text = conf.read_text(encoding="utf-8")
            self.assertIn('MatchProduct    "ADS7846 Touchscreen"', text)
            self.assertIn('Driver          "evdev"', text)
            self.assertIn('Option          "Calibration" "115 3700 3865 155"', text)
            self.assertIn('Option          "SwapAxes" "1"', text)

    def test_parse_xinput_calibrator_output_with_and_without_swap_axes(self):
        sample_with_swap = (
            'Section "InputClass"\n'
            '\tIdentifier\t"calibration"\n'
            '\tMatchProduct\t"ADS7846 Touchscreen"\n'
            '\tOption\t"Calibration"\t"120 3890 3910 140"\n'
            '\tOption\t"SwapAxes"\t"1"\n'
            'EndSection\n'
        )
        res = run_installer_func(
            'parse_xinput_calibrator_output "$RAW" 0',
            env_overrides={"RAW": sample_with_swap},
        )
        self.assertEqual(res.returncode, 0, msg=res.stderr)
        self.assertEqual(res.stdout.strip(), "120 3890 3910 140|1")

        sample_without_swap = (
            'Section "InputClass"\n'
            '    Option "Calibration" "3750 110 160 3840"\n'
            'EndSection\n'
        )
        res_fallback = run_installer_func(
            'parse_xinput_calibrator_output "$RAW" 1',
            env_overrides={"RAW": sample_without_swap},
        )
        self.assertEqual(res_fallback.returncode, 0, msg=res_fallback.stderr)
        self.assertEqual(res_fallback.stdout.strip(), "3750 110 160 3840|1")

        res_invalid = run_installer_func(
            'parse_xinput_calibrator_output "Error: no calibratable devices found" 1'
        )
        self.assertNotEqual(res_invalid.returncode, 0)


if __name__ == "__main__":
    unittest.main()
