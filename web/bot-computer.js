
(() => {
  const action = (label, onClick, style) => {
    const button = el('button', label, style);
    button.type = 'button';
    button.onclick = async () => {
      button.disabled = true;
      try { await onClick(); }
      catch (error) { toast(error.message); }
      finally { button.disabled = false; }
    };
    return button;
  };

  function showBots() {
    const content = workbench('Bots');
    const controls = el('div', undefined, 'phone-controls');
    controls.append(
      action('New bot task', () => {
        if (busy) throw new Error('Finish the current task before starting a new one.');
        $('#workbench').close();
        $('#newChat').click();
      }, 'primary'),
      action('Scheduled tasks', () => $('#schedulesBtn').click()),
      action('Bot computer', () => showBotComputer())
    );
    content.append(el('p', 'Start an agent task or schedule one to run on this McCode host.', 'muted'), controls);

    const rosterHost = el('section', undefined, 'bots-roster-host');
    content.append(rosterHost);
    if (window.McCodeRoster && typeof window.McCodeRoster.open === 'function') {
      try {
        window.McCodeRoster.open(rosterHost, {transport: api});
      } catch (error) {
        rosterHost.replaceChildren(el('p', error.message, 'error'));
      }
    } else {
      rosterHost.replaceChildren(el('p', 'Bot roster controls could not be loaded.', 'muted'));
    }
  }

  function showBotComputer() {
    const content = workbench('Bot computer');
    const status = el('p', 'Checking the bot computer…', 'phone-status');
    status.setAttribute('role', 'status');
    const controls = el('div', undefined, 'phone-controls');
    const terminal = el('section');
    const prompt = field(terminal, 'Linux command', '');
    const output = el('pre');
    output.setAttribute('aria-live', 'polite');
    const snapshots = el('section');
    const snapshotControls = el('div', undefined, 'phone-controls');
    const snapshotName = field(snapshots, 'Snapshot name', '');
    const snapshotList = el('div');
    const run = action('Run in bot computer', async () => {
      output.textContent = 'Running…';
      try {
        const result = await api('/bot-computer', {action: 'command', command: prompt.value});
        output.textContent = [result.stdout, result.stderr, 'Exit code ' + result.exit_code]
          .filter(Boolean).join('\n');
      } catch (error) {
        output.textContent = error.message;
      }
    }, 'primary');
    prompt.onkeydown = event => {
      if (event.key === 'Enter' && !run.disabled) { event.preventDefault(); run.click(); }
    };
    const save = action('Save snapshot', () => perform('snapshot', snapshotName.value.trim()));
    terminal.append(run, output);
    snapshotControls.append(save);
    snapshots.append(snapshotControls, snapshotList);
    content.append(status, controls, terminal, snapshots);

    async function perform(actionName, name) {
      status.textContent = actionName === 'start' ? 'Starting the Linux guest…' : 'Updating the bot computer…';
      try { render(await api('/bot-computer', {action: actionName, name})); }
      catch (error) { status.textContent = error.message; }
    }

    function render(state) {
      const running = state.state === 'running', stopped = state.state === 'stopped';
      const available = running || stopped;
      status.textContent = available ? 'Dedicated Linux computer · ' + state.state :
        state.detail || 'This McCode host has no provisioned bot computer.';
      controls.replaceChildren(action('Refresh', refresh));
      if (available) controls.append(action(running ? 'Shut down' : 'Start', () =>
        perform(running ? 'stop' : 'start'), running ? undefined : 'primary'));
      terminal.hidden = !running;
      snapshots.hidden = !available;
      snapshotName.disabled = save.disabled = !stopped;
      snapshotList.replaceChildren(el('h3', 'Snapshots'));
      if (!stopped) snapshotList.append(el('p', 'Shut down the guest to save or restore a snapshot.', 'muted'));
      if (!state.snapshots?.length) snapshotList.append(el('p', 'No snapshots saved.', 'muted'));
      for (const name of state.snapshots || []) {
        const row = el('div', undefined, 'config-location');
        const restore = action('Restore', async () => {
          if (window.confirm('Restore ' + name + '? Changes made after this snapshot will be replaced.')) {
            await perform('restore', name);
          }
        });
        restore.disabled = !stopped;
        row.append(el('strong', name), restore);
        snapshotList.append(row);
      }
    }

    async function refresh() {
      try { render(await api('/bot-computer')); }
      catch (error) { status.textContent = error.message; }
    }
    terminal.hidden = snapshots.hidden = true;
    refresh();
  }

  async function showComputers() {
    const content = workbench('Computers & devices');
    const status = el('p', 'Loading devices…', 'phone-status');
    status.setAttribute('role', 'status');
    const controls = el('div', undefined, 'phone-controls');
    const list = el('div');
    content.append(status, controls, list);

    async function refresh() {
      const [host, companion, identity] = await Promise.all([api('/mobile/devices'), api('/mobile'), api('/version')]);
      status.textContent = host.host + ' · ' + identity.application_version + ' · ' +
        (companion.enabled ? 'Pairing available' : 'Pairing stopped');
      controls.replaceChildren(action('Refresh', refresh));
      controls.append(action(companion.enabled ? 'Pair another device' : 'Start device pairing', async () => {
        if (!companion.enabled) {
          await api('/mobile', {enabled: true});
          await refresh();
          return;
        }
        $('#phoneBtn').click();
      }, 'primary'));

      const heading = el('h3', 'Paired devices');
      list.replaceChildren(heading);
      if (!host.devices.length) list.append(el('p', 'No devices have paired yet.', 'muted'));
      for (const device of host.devices) {
        const row = el('div', undefined, 'config-location');
        const label = el('span');
        label.append(el('strong', device.name),
                     el('small', device.recent && companion.enabled ? 'Recently active' : 'Paired'));
        row.append(label, action('Disconnect', async () => {
          await api('/mobile/devices/' + encodeURIComponent(device.id) + '/disconnect', {});
          await refresh();
        }));
        list.append(row);
      }

      if (companion.enabled) {
        const links = [...new Set([...(companion.lan_urls || []), companion.remote_url]
          .filter(address => address && !/^https?:\/\/(?:localhost|127\.0\.0\.1)(?:[:/]|$)/i.test(address)))];
        if (links.length) {
          list.append(el('h3', 'Connect another computer or phone'),
            el('p', 'Open one of these addresses on the other device, enter a name and the pairing code from Pair another device.', 'muted'));
          for (const address of links) {
            const row = el('div', undefined, 'config-location');
            const label = el('span');
            label.append(el('small', address));
            row.append(label, action('Copy address', async () => {
              await navigator.clipboard.writeText(address);
              toast('Pairing address copied');
            }));
            list.append(row);
          }
        }
      }
      list.append(el('h3', 'Bot computer'), action('Open bot computer', showBotComputer));
    }

    try { await refresh(); }
    catch (error) { status.textContent = error.message; }
  }

  $('#botsBtn').onclick = showBots;
  $('#devicesBtn').onclick = showComputers;
  $('#settingsDevicesBtn').onclick = showComputers;
  window.McCodeBotComputer = {showSettings: showComputers};
})();

