"""Regression checks for repeated Qt visibility and launcher events."""
import os
import subprocess
from unittest.mock import Mock

import pytest

from mccode import tor_browser


def test_restore_and_pop_out_do_not_launch_again():
    from mccode.desktop_privacy import TorPanel

    panel = Mock(first_show=True, rehosting=True, browser=None)
    panel.open_once.side_effect = lambda: TorPanel.open_once(panel)
    panel.open_once()
    panel.ensure_embedded.assert_not_called()
    TorPanel.finish_move(panel)
    for _ in range(25):
        panel.open_once()
        panel.rehosting = True
        TorPanel.finish_move(panel)
    panel.ensure_embedded.assert_called_once_with()


def test_transient_handle_failure_keeps_container():
    from mccode.desktop_privacy import TorPanel

    panel = Mock(lost_checks=0, rehosting=False)
    panel.window_handle.side_effect = [None, None, 9] * 20
    for _ in range(60):
        TorPanel.find_window(panel)
    panel.detach.assert_not_called()
    panel.ensure_embedded.assert_not_called()


def test_repeated_launch_reuses_live_child(monkeypatch, tmp_path):
    from mccode import tor_bidi

    install = {'firefox': tmp_path / 'firefox.exe', 'browser_dir': tmp_path}
    monkeypatch.setattr(tor_bidi, 'ENDPOINT_FILE', tmp_path / 'endpoint.json')
    monkeypatch.setattr(tor_browser, '_LAUNCHED', {})
    monkeypatch.setattr(tor_browser, '_bundle_process_running', Mock(return_value=False))
    monkeypatch.setattr(tor_browser.threading, 'Thread', Mock())
    start = Mock()
    monkeypatch.setattr(subprocess, 'Popen', start)
    start.return_value.poll.return_value = None
    assert tor_browser._launch(install)
    assert not tor_browser._launch(install)
    start.assert_called_once()
    start.return_value.poll.return_value = 0
    assert tor_browser._launch(install)
    assert start.call_count == 2


@pytest.mark.skipif(os.name != 'nt', reason='Windows process discovery')
def test_process_timeout_does_not_start_a_second_browser(monkeypatch, tmp_path):
    start = Mock()
    monkeypatch.setattr(subprocess, 'Popen', start)
    monkeypatch.setattr(subprocess, 'run', Mock(side_effect=subprocess.TimeoutExpired('probe', 8)))
    with pytest.raises(RuntimeError, match='existing Tor Browser'):
        tor_browser._launch({'firefox': tmp_path / 'firefox.exe', 'browser_dir': tmp_path})
    start.assert_not_called()
