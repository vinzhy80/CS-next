import os
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PREPARE_PROOT = ROOT / "spikes" / "android-runtime" / "prepare-proot.sh"
MAIN_ACTIVITY = ROOT / "android" / "app" / "src" / "main" / "java" / "app" / "csnext" / "diagnostic" / "MainActivity.kt"


class PrepareProotScriptTests(unittest.TestCase):
    def test_android_apt_config_uses_relocated_apt_key(self):
        source = MAIN_ACTIVITY.read_text(encoding="utf-8")
        self.assertIn(
            'Dir::Bin::apt-key "${prefix.absolutePath}/bin/apt-key";',
            source,
        )

    def test_apt_uses_relocated_prefix_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            prefix = Path(tmp) / "usr"
            apt_config = prefix / "etc" / "apt" / "apt.conf"
            apt_config.parent.mkdir(parents=True)
            apt_config.write_text('Dir "/";\n', encoding="utf-8")

            apt_get = prefix / "bin" / "fake-apt-get"
            apt_get.parent.mkdir(parents=True)
            apt_get.write_text(
                '#!/bin/sh\nprintf "%s\\n" "$APT_CONFIG" >> "$APT_ENV_LOG"\n',
                encoding="utf-8",
            )
            apt_get.chmod(0o755)

            proot = prefix / "bin" / "proot"
            proot.write_text(
                '#!/bin/sh\n'
                '[ "$1" = "--version" ] && echo "proot test"\n'
                "exit 0\n",
                encoding="utf-8",
            )
            proot.chmod(0o755)
            loader = prefix / "libexec" / "proot" / "loader"
            loader.parent.mkdir(parents=True)
            loader.write_text("#!/bin/sh\n", encoding="utf-8")
            loader.chmod(0o755)
            dpkg_query = prefix / "bin" / "dpkg-query"
            dpkg_query.write_text('#!/bin/sh\necho "test-version"\n', encoding="utf-8")
            dpkg_query.chmod(0o755)

            apt_env_log = Path(tmp) / "apt-env.log"
            env = os.environ.copy()
            env.update(
                PREFIX=str(prefix),
                APT_GET=str(apt_get),
                APT_ENV_LOG=str(apt_env_log),
            )
            result = subprocess.run(
                ["bash", str(PREPARE_PROOT)],
                env=env,
                capture_output=True,
                text=True,
                check=False,
                timeout=10,
            )

            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(
                apt_env_log.read_text(encoding="utf-8").splitlines(),
                [str(apt_config), str(apt_config)],
            )


if __name__ == "__main__":
    unittest.main()
