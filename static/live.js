// Mengganti data simulasi di dashboard dengan data asli dari /data
window.addEventListener('load', () => {
  const el = id => document.getElementById(id);
  const text = (id, value) => { el(id).textContent = value; };
  const num = (v, digits = 2, unit = '') => v === null ? '--' : v.toFixed(digits) + unit;

  // Matikan semua kontrol simulasi (tidak mengirim apa pun ke drone)
  document.querySelectorAll('.sim-controls button, .command-bar button, .command-bar input, .command-bar select')
    .forEach(c => { c.disabled = true; c.style.opacity = 0.4; c.title = 'Belum terhubung ke drone'; });

  // Hapus data contoh
  state.logs = [];
  renderLogTable();
  state.history = { alt: [], lat: [] };
  drawTelemetryChart();
  text('jsonInspector', 'Pipeline AI belum terhubung.');
  text('totalLatencyPill', 'Total: --');
  el('guardrailBanner').firstElementChild.textContent = 'Guardrail belum terhubung.';
  ['latLayer1', 'latLayer2', 'latLayer3', 'latLayer4'].forEach(id => text(id, '-- ms'));

  async function poll() {
    let d = null;
    try {
      const res = await fetch('/data', { cache: 'no-store', signal: AbortSignal.timeout(2000) });
      if (res.ok) d = await res.json();
    } catch (e) { /* server mati atau jaringan putus */ }

    const ok = d !== null && d.connected;
    text('tagPixhawk', ok ? 'CONNECTED' : 'OFFLINE');
    el('tagPixhawk').className = 'pill-status-tag ' + (ok ? 'tag-lime' : 'tag-coral');
    el('dotPixhawk').className = 'pulse-dot ' + (ok ? 'lime' : 'coral');
    text('subPixhawk', ok ? 'HEARTBEAT OK • USB' : 'Tidak ada data');
    if (d) text('subRpi', `CPU ${num(d.cpu_temp, 1, '°C')} • RAM ${d.ram ?? '--'}%`);

    // Kalau putus, tampilkan "--" supaya data lama tidak dikira data baru
    const v = key => ok ? d[key] : null;

    text('valFlightMode', v('mode') ?? '--');
    text('badgeArmStatus', !ok ? 'NO DATA' : d.armed ? 'ARMED' : 'DISARMED');
    text('valBattery', `${num(v('voltage'), 1, ' V')} (${v('battery') ?? '--'}%)`);
    el('batteryFill').style.width = (v('battery') ?? 0) + '%';
    text('valNavLock', `${v('sats') ?? '--'} Sats`);
    text('valAltitude', num(v('altitude')));
    text('valSpeed', `${num(v('groundspeed'))} m/s • ${num(v('climb'))} m/s`);
    text('valHeading', num(v('heading'), 0, '°'));
    text('valPitch', num(v('pitch'), 1, '°'));
    text('valRoll', num(v('roll'), 1, '°'));
    text('valYaw', num(v('yaw'), 1, '°'));
    drawHorizonGauge(v('pitch') ?? 0, v('roll') ?? 0);
    if (v('altitude') !== null) pushChartData(v('altitude'), 0);

    setTimeout(poll, 250);
  }
  poll();
});
