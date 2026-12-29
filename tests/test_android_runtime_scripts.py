import os
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PREPARE_PROOT = ROOT / "spikes" / "android-runtime" / "prepare-proot.sh"
INSTALL_DEBIAN = ROOT / "spikes" / "android-runtime" / "install-debian-rootfs.sh"
MAIN_ACTIVITY = ROOT / "android" / "app" / "src" / "main" / "java" / "app" / "csnext" / "diagnostic" / "RuntimeSetup.kt"
PRODUCT_SHELL = ROOT / "android" / "app" / "src" / "main" / "java" / "app" / "csnext" / "diagnostic" / "ProductShellActivity.kt"
STUDIO_ACTIVITY = ROOT / "android" / "app" / "src" / "main" / "java" / "app" / "csnext" / "diagnostic" / "StudioActivity.kt"
RESEARCH_ACTIVITY = ROOT / "android" / "app" / "src" / "main" / "java" / "app" / "csnext" / "diagnostic" / "ResearchActivity.kt"
ANDROID_MANIFEST = ROOT / "android" / "app" / "src" / "main" / "AndroidManifest.xml"
RUNTIME_RECOVERY = ROOT / "android" / "app" / "src" / "main" / "java" / "app" / "csnext" / "diagnostic" / "RuntimeRecovery.kt"
RUNTIME_SERVICE = ROOT / "android" / "app" / "src" / "main" / "java" / "app" / "csnext" / "diagnostic" / "RuntimeProvisioningService.kt"


class CurrentProductUiTests(unittest.TestCase):
    HOME = ROOT / "android/app/src/main/java/app/csnext/diagnostic/HomeActivity.kt"
    BRIDGE_CLIENT = ROOT / "android/app/src/main/java/app/csnext/diagnostic/CsBridgeClient.kt"
    BUILD_GRADLE = ROOT / "android/app/build.gradle.kts"
    ANDROID_WORKFLOW = ROOT / ".github/workflows/android-build.yml"

    def test_home_is_conversation_first_and_uses_local_bridge(self):
        source = self.HOME.read_text(encoding="utf-8")
        for action in ("conversation.list", "conversation.create", "conversation.get",
                       "conversation.message.append", "agent.respond"):
            self.assertIn(action, source)
        for mandatory_setup in ("workspace.create", "project.create", "workspace.update_dna"):
            self.assertNotIn(mandatory_setup, source)
        self.assertIn("SecureRandom().nextBytes(bytes)", source)
        self.assertIn('putString("bridge_token"', source)
        self.assertIn("CsBridgeService.ACTION_START", source)
        self.assertIn("Dispatchers.IO", source)
        self.assertIn("Jawaban dibuat melalui provider", source)
        self.assertIn("PasswordVisualTransformation()", source)
        self.assertIn("ProviderSecretStore.save(context, apiKey, provider.trim(), model.trim())", source)
        self.assertIn("ActivityResultContracts.OpenMultipleDocuments()", source)
        self.assertIn("uploadConversationAttachment", source)
        self.assertIn("conversation.artifact.list", source)
        self.assertIn("Cari percakapan", source)
        self.assertIn("conversation.update", source)
        self.assertIn('put("status", "archived")', source)
        self.assertIn("Android Keystore", source)

    def test_home_does_not_restore_retired_activities_or_navigation(self):
        source = self.HOME.read_text(encoding="utf-8")
        for retired in ("ProductShellActivity", "StudioActivity", "LibraryActivity", "ResearchActivity",
                        "Home/Inbox/Explore/Copilot"):
            self.assertNotIn(retired, source)

    def test_android_manifest_exposes_private_export_cache_and_current_launcher(self):
        manifest = ANDROID_MANIFEST.read_text(encoding="utf-8")
        self.assertIn("androidx.core.content.FileProvider", manifest)
        self.assertIn('${applicationId}.fileprovider', manifest)
        self.assertIn("@xml/file_paths", manifest)
        self.assertIn('android:name=".HomeActivity"', manifest)
        self.assertIn('android:name="android.intent.action.MAIN"', manifest)

    def test_bridge_client_streams_bounded_binary_downloads(self):
        source = self.BRIDGE_CLIENT.read_text(encoding="utf-8")
        self.assertIn("fun downloadToFile(", source)
        self.assertIn('"/v1/media/download?"', source)
        self.assertIn("MAX_BINARY_BYTES", source)
        self.assertIn("instanceFollowRedirects = false", source)

    def test_product_build_targets_private_product_application(self):
        gradle = self.BUILD_GRADLE.read_text(encoding="utf-8")
        self.assertIn('gradleProperty("productBuild")', gradle)
        self.assertIn('getOrElse("app.csnext")', gradle)
        self.assertIn('getOrElse("CS-next")', gradle)
        workflow = self.ANDROID_WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("-PproductBuild=true", workflow)
        self.assertIn("cs-next-product-debug", workflow)

    def test_multimodal_mcp_smoke_script_has_valid_shell_and_live_gate(self):
        script = ROOT / "spikes/cybara/test-mcp-contract.sh"
        result = subprocess.run(["bash", "-n", str(script)], capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        source = script.read_text(encoding="utf-8")
        self.assertIn("CYBARA_MULTIMODAL_PROVIDER_SMOKE", source)
        self.assertIn("CYBARA_MULTIMODAL_CONFIRMED", source)
        self.assertIn("payload_delivery.overall_state", source)

    def test_debian_rootfs_installs_ffmpeg_for_media_render(self):
        source = INSTALL_DEBIAN.read_text(encoding="utf-8")
        self.assertIn("python3 ffmpeg", source)
        self.assertIn("python3 ffmpeg ffprobe;", source)


class PrepareProotScriptTests(unittest.TestCase):
    def test_android_apt_config_uses_relocated_apt_key(self):
        source = MAIN_ACTIVITY.read_text(encoding="utf-8")
        self.assertIn(
            'Dir::Bin::apt-key "${prefix.absolutePath}/bin/apt-key";',
            source,
        )

    def test_android_apt_config_uses_relocated_dpkg_path(self):
        source = MAIN_ACTIVITY.read_text(encoding="utf-8")
        self.assertIn(
            'DPkg::Path "${prefix.absolutePath}/bin";',
            source,
        )

    def test_android_apt_config_uses_relocated_dpkg_admin_dir(self):
        source = MAIN_ACTIVITY.read_text(encoding="utf-8")
        self.assertIn(
            'Dpkg::Options:: "--admindir=${prefix.absolutePath}/var/lib/dpkg";',
            source,
        )

    def test_android_apt_config_relocates_termux_package_paths(self):
        source = MAIN_ACTIVITY.read_text(encoding="utf-8")
        self.assertIn('File(aptRoot, "data/data/com.termux/files/usr")', source)
        self.assertIn('Os.symlink(prefix.absolutePath, termuxUsr.absolutePath)', source)
        self.assertIn(
            'Dpkg::Options:: "--instdir=${aptRoot.absolutePath}";',
            source,
        )

    def test_android_apt_config_runs_maintainer_scripts_without_chroot(self):
        source = MAIN_ACTIVITY.read_text(encoding="utf-8")
        self.assertIn('Dpkg::Options:: "--force-script-chrootless";', source)

    def test_android_apt_config_keeps_existing_conffiles_without_prompt(self):
        source = MAIN_ACTIVITY.read_text(encoding="utf-8")
        self.assertIn('Dpkg::Options:: "--force-confdef";', source)
        self.assertIn('Dpkg::Options:: "--force-confold";', source)

    def test_android_script_runs_noninteractively_without_stdin(self):
        source = MAIN_ACTIVITY.read_text(encoding="utf-8")
        self.assertIn("process.outputStream.close()", source)
        self.assertNotIn('.redirectInput(File("/dev/null"))', source)
        cybara_source = (
            ROOT / "android/app/src/main/java/app/csnext/diagnostic/CybaraConfiguration.kt"
        ).read_text(encoding="utf-8")
        self.assertIn("process.outputStream.close()", cybara_source)
        self.assertNotIn('.redirectInput(File("/dev/null"))', cybara_source)
        self.assertIn('put("DEBIAN_FRONTEND", "noninteractive")', source)
        for script in (PREPARE_PROOT, INSTALL_DEBIAN):
            self.assertIn(
                "export DEBIAN_FRONTEND=noninteractive",
                script.read_text(encoding="utf-8"),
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
                'if [ "$1" = "--help" ]; then echo "proot test"; exit 0; fi\n'
                'if [ "$1" = "--version" ]; then echo "proot test version"; exit 0; fi\n'
                'printf "%s\\n" "$@" >> "$PROOT_ARG_LOG"\n'
                'case "$1" in --bind=*) shift; exec "$@";; esac\n'
                "exit 1\n",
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
            proot_arg_log = Path(tmp) / "proot-args.log"
            env = os.environ.copy()
            env.update(
                PREFIX=str(prefix),
                APT_GET=str(apt_get),
                APT_ENV_LOG=str(apt_env_log),
                PROOT_ARG_LOG=str(proot_arg_log),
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
                [str(apt_config), str(apt_config), str(apt_config)],
            )
            self.assertIn(
                f"--bind={prefix}:/data/data/com.termux/files/usr",
                proot_arg_log.read_text(encoding="utf-8"),
            )

    def test_android_install_points_python_at_relocated_ca_bundle(self):
        source = INSTALL_DEBIAN.read_text(encoding="utf-8")
        self.assertIn(
            'export SSL_CERT_FILE="${SSL_CERT_FILE:-$PREFIX/etc/tls/cert.pem}"',
            source,
        )
        self.assertIn('export TERMUX_VERSION="${TERMUX_VERSION:-0.118.0}"', source)

    def test_android_install_wraps_proot_with_relocated_loader_env(self):
        source = INSTALL_DEBIAN.read_text(encoding="utf-8")
        self.assertIn('PROOT_WRAPPER="$PROOT_TMP_DIR/proot-wrapper"', source)
        self.assertIn('export PROOT_LOADER="$PROOT_LOADER"', source)
        self.assertIn('export PD_PROOT_BIN="$PROOT_WRAPPER"', source)
        self.assertIn('login --isolated "$CONTAINER_NAME" --', source)

    def test_debian_install_wraps_termux_apt_and_uses_relocated_python_home(self):
        with tempfile.TemporaryDirectory() as tmp:
            prefix = Path(tmp) / "usr"
            apt_config = prefix / "etc" / "apt" / "apt.conf"
            apt_config.parent.mkdir(parents=True)
            apt_config.write_text('Dir "/";\n', encoding="utf-8")
            cert_bundle = prefix / "etc" / "tls" / "cert.pem"
            cert_bundle.parent.mkdir(parents=True)
            cert_bundle.write_text("test-ca\n", encoding="utf-8")

            apt_log = Path(tmp) / "apt.log"
            apt_get = prefix / "bin" / "fake-apt-get"
            apt_get.parent.mkdir(parents=True)
            apt_get.write_text(
                '#!/bin/sh\nprintf "%s|%s\\n" "$APT_CONFIG" "$*" >> "$APT_LOG"\n',
                encoding="utf-8",
            )
            apt_get.chmod(0o755)

            proot_log = Path(tmp) / "proot.log"
            proot = prefix / "bin" / "proot"
            proot.write_text(
                '#!/bin/sh\n'
                'printf "%s\\n" "$@" >> "$PROOT_LOG"\n'
                'case "$1" in --bind=*) shift; exec "$@";; esac\n'
                "exit 1\n",
                encoding="utf-8",
            )
            proot.chmod(0o755)
            loader = prefix / "libexec" / "proot" / "loader"
            loader.parent.mkdir(parents=True)
            loader.write_text("#!/bin/sh\n", encoding="utf-8")
            loader.chmod(0o755)

            pd_bin = prefix / "bin" / "proot-distro"
            pd_bin.write_text("#!/bin/sh\n", encoding="utf-8")
            pd_bin.chmod(0o755)
            python_log = Path(tmp) / "python.log"
            pd_python = prefix / "bin" / "python3"
            pd_python.write_text(
                '#!/bin/sh\n'
                'printf "PYTHONHOME=%s\\nARGS=%s\\nSSL_CERT_FILE=%s\\nPD_PROOT_BIN=%s\\n" "$PYTHONHOME" "$*" "$SSL_CERT_FILE" "$PD_PROOT_BIN" >> "$PYTHON_LOG"\n'
                'if [ "$2" = "install" ]; then\n'
                '  for tool in bash apt-get curl env grep jq seq od tr mktemp sleep python3 ffmpeg ffprobe; do\n'
                '    mkdir -p "$CS_TEST_ROOTFS/usr/bin"\n'
                '    printf "#!/bin/sh\\nexit 0\\n" > "$CS_TEST_ROOTFS/usr/bin/$tool"\n'
                '    chmod +x "$CS_TEST_ROOTFS/usr/bin/$tool"\n'
                '  done\n'
                "fi\n",
                encoding="utf-8",
            )
            pd_python.chmod(0o755)

            rootfs = prefix / "var" / "lib" / "proot-distro" / "containers" / "cs-debian" / "rootfs"
            home = Path(tmp) / "home"
            env = os.environ.copy()
            env.update(
                PREFIX=str(prefix),
                APT_GET=str(apt_get),
                APT_CONFIG=str(apt_config),
                CS_RUNTIME_HOME=str(home),
                CS_TEST_ROOTFS=str(rootfs),
                APT_LOG=str(apt_log),
                PROOT_LOG=str(proot_log),
                PYTHON_LOG=str(python_log),
                TERMUX_APP__PACKAGE_NAME="app.csnext.test",
            )
            result = subprocess.run(
                ["bash", str(INSTALL_DEBIAN)],
                env=env,
                capture_output=True,
                text=True,
                check=False,
                timeout=10,
            )

            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(len(apt_log.read_text(encoding="utf-8").splitlines()), 2)
            self.assertEqual(
                proot_log.read_text(encoding="utf-8").count(
                    f"--bind={prefix}:/data/data/com.termux/files/usr"
                ),
                2,
            )
            python_log_text = python_log.read_text(encoding="utf-8")
            self.assertIn(f"PYTHONHOME={prefix}", python_log_text)
            self.assertIn(f"SSL_CERT_FILE={cert_bundle}", python_log_text)
            wrapper = prefix / "tmp" / "csnext-proot" / "proot-wrapper"
            self.assertIn(f"PD_PROOT_BIN={wrapper}", python_log_text)
            wrapper_text = wrapper.read_text(encoding="utf-8")
            self.assertIn("#!/system/bin/sh", wrapper_text)
            self.assertIn(f'export LD_LIBRARY_PATH="{prefix}/lib"', wrapper_text)
            self.assertIn(f'export PROOT_LOADER="{prefix}/libexec/proot/loader"', wrapper_text)
            self.assertIn(f'exec "{prefix}/bin/proot" "$@"', wrapper_text)


AGENT_CHECK = ROOT / "spikes" / "cybara" / "run-agent-check.sh"
ANDROID_AGENT_CHECK = ROOT / "spikes" / "android-runtime" / "run-debian-agent-check.sh"


class AgentCheckScriptTests(unittest.TestCase):
    def test_agent_check_verifies_provider_chat_and_readonly_cs_tools(self):
        source = AGENT_CHECK.read_text(encoding="utf-8")
        self.assertIn(': "${CYBARA_AGENT_NAME:?', source)
        self.assertIn(': "${CS_ALLOW_SCOPE:?', source)
        self.assertIn('request POST /api/chat', source)
        self.assertIn('cs-next-project', source)
        self.assertIn('call_mcp "cs.list_research"', source)
        self.assertIn('call_mcp "cs.get_context"', source)
        self.assertIn("isError == false", source)

    def test_android_wrapper_runs_agent_check_in_guest(self):
        source = ANDROID_AGENT_CHECK.read_text(encoding="utf-8")
        self.assertIn('for name in PROOT_BIN DEBIAN_ROOTFS CS_DATA_DIR CYBARA_API_KEY CYBARA_AGENT_NAME CS_ALLOW_SCOPE; do', source)
        self.assertIn('cp "$CHECK_SOURCE" "$CS_DATA_DIR/run-agent-check.sh"', source)
        self.assertIn('--bind="$CS_DATA_DIR:/mnt/csdata"', source)
        self.assertIn('CYBARA_AGENT_NAME="$CYBARA_AGENT_NAME"', source)
        self.assertIn('CS_ALLOW_SCOPE="$CS_ALLOW_SCOPE"', source)
        self.assertIn('CS_REFERENCE_ID="$CS_REFERENCE_ID"', source)
        self.assertIn('"$GUEST_BASH" /mnt/csdata/run-agent-check.sh', source)

    def test_agent_check_passes_with_fake_gateway_responses(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fake_bin = root / "bin"
            fake_bin.mkdir()
            fake_curl = fake_bin / "curl"
            fake_curl.write_text(
                "#!/usr/bin/env python3\n"
                "import json, os, sys\n"
                "args = sys.argv[1:]\n"
                "method, out, data_file, url = 'GET', None, None, None\n"
                "i = 0\n"
                "while i < len(args):\n"
                "    a = args[i]\n"
                "    if a == '-X':\n"
                "        method = args[i+1]; i += 2\n"
                "    elif a == '-o':\n"
                "        out = args[i+1]; i += 2\n"
                "    elif a == '--data-binary':\n"
                "        data_file = args[i+1].lstrip('@'); i += 2\n"
                "    elif a == '-H':\n"
                "        i += 2\n"
                "    elif a.startswith('-'):\n"
                "        i += 1\n"
                "    else:\n"
                "        url = a; i += 1\n"
                "body = {}\n"
                "if data_file:\n"
                "    body = json.loads(open(data_file, encoding='utf-8').read())\n"
                "if url.endswith('/api/agents'):\n"
                "    data = {'agents': [{'id': 'agent-1', 'name': os.environ['CYBARA_AGENT_NAME']}]}\n"
                "elif url.endswith('/api/chat'):\n"
                "    assert 'CSNEXT_ANDROID_AGENT_OK' in body.get('message', '')\n"
                "    data = {'sessionId': 'sess-1', 'response': 'CSNEXT_ANDROID_AGENT_OK'}\n"
                "elif url.endswith('/api/mcp/servers'):\n"
                "    data = {'servers': [{'id': 'srv-1', 'name': 'cs-next-project', 'status': 'running', 'toolCount': 9}]}\n"
                "elif url.endswith('/api/mcp/srv-1/call'):\n"
                "    if body.get('tool') == 'cs.list_research':\n"
                "        text = json.dumps({'items': [], 'returned': 0, 'truncated': False})\n"
                "    elif body.get('tool') == 'cs.get_context':\n"
                "        text = json.dumps({'workspace': {'id': 'w'}, 'project': {'id': 'p'}})\n"
                "    else:\n"
                "        raise SystemExit('unexpected tool ' + str(body.get('tool')))\n"
                "    data = {'isError': False, 'content': [{'type': 'text', 'text': text}]}\n"
                "else:\n"
                "    raise SystemExit('unexpected request ' + method + ' ' + str(url))\n"
                "payload = json.dumps(data)\n"
                "if out:\n"
                "    open(out, 'w', encoding='utf-8').write(payload)\n"
                "else:\n"
                "    print(payload)\n"
                "print('200')\n",
                encoding="utf-8",
            )
            fake_curl.chmod(0o755)
            env = os.environ.copy()
            env.update(
                PATH=f"{fake_bin}:{env.get('PATH', '/usr/bin:/bin')}",
                CYBARA_API_KEY="test-gateway-key",
                CYBARA_AGENT_NAME="CS-next kilo agent",
                CYBARA_GATEWAY_URL="http://127.0.0.1:4269",
                CS_ALLOW_SCOPE="11111111-1111-1111-1111-111111111111:22222222-2222-2222-2222-222222222222",
                TMPDIR=str(root),
            )
            result = subprocess.run(
                ["bash", str(AGENT_CHECK)],
                env=env,
                capture_output=True,
                text=True,
                check=False,
                timeout=20,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("PASS: provider-backed Cybara chat returned the expected marker", result.stdout)
            self.assertIn("PASS: real cs.list_research call returned scoped Project data", result.stdout)
            self.assertIn("PASS: real cs.get_context call returned a bounded Project context", result.stdout)


if __name__ == "__main__":
    unittest.main()
