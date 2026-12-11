/* =====================================================================
   Instant Ola Outstation & Uber Intercity Vehicle Fetcher Modal
   Automatically captures trip source/destination + coordinates on click
   and fetches route distance, drive time, and tiered vehicle options.
   ===================================================================== */
(function () {
  const _state = {
    provider: 'ola',
    source: '',
    destination: '',
    sourceLat: null,
    sourceLon: null,
    destLat: null,
    destLon: null,
    travelers: 2,
    tripType: 'one_way',
    fallbackUrl: '',
    data: null,
  };

  function _esc(str) {
    return String(str || '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function _fmtINR(n) {
    return '₹' + Math.round(Number(n || 0)).toLocaleString('en-IN');
  }

  function _ensureModal() {
    let modalEl = document.getElementById('rideshareVehiclesModal');
    if (modalEl) return modalEl;

    const wrapper = document.createElement('div');
    wrapper.innerHTML = `
      <div class="modal fade" id="rideshareVehiclesModal" tabindex="-1" aria-labelledby="rideshareModalTitle" aria-hidden="true">
        <div class="modal-dialog modal-lg modal-dialog-centered modal-dialog-scrollable">
          <div class="modal-content border-0 shadow-lg rounded-4 overflow-hidden">
            <div class="modal-header border-0 text-white py-3 px-4" id="rideshareModalHeader" style="background: linear-gradient(135deg, #07192F 0%, #0F294A 100%);">
              <div>
                <h5 class="modal-title fw-bold mb-0 d-flex align-items-center gap-2" id="rideshareModalTitle">
                  <i class="bi bi-taxi-front-fill text-warning"></i>
                  <span id="rideshareTitleText">Fetching Intercity Vehicles...</span>
                </h5>
                <div class="small text-white-50 mt-1" id="rideshareRouteSubtitle">Capturing pickup &amp; drop-off locations...</div>
              </div>
              <button type="button" class="btn-close btn-close-white" data-bs-dismiss="modal" aria-label="Close"></button>
            </div>
            <div class="modal-body p-4 bg-light">
              <div class="d-flex justify-content-between align-items-center flex-wrap gap-2 mb-3">
                <div class="btn-group btn-group-sm" role="group" aria-label="Switch Rideshare Provider">
                  <button type="button" class="btn btn-outline-success fw-bold" id="rsBtnProvOla" onclick="window._switchRideshareProvider('ola')">
                    <i class="bi bi-taxi-front-fill me-1"></i>Ola Outstation
                  </button>
                  <button type="button" class="btn btn-outline-dark fw-bold" id="rsBtnProvUber" onclick="window._switchRideshareProvider('uber')">
                    <i class="bi bi-car-front-fill me-1"></i>Uber Intercity
                  </button>
                </div>
                <div class="btn-group btn-group-sm" role="group" aria-label="Trip Type">
                  <button type="button" class="btn btn-primary fw-semibold" id="rsBtnOneWay" onclick="window._switchRideshareTripType('one_way')">One-Way</button>
                  <button type="button" class="btn btn-outline-primary fw-semibold" id="rsBtnRoundTrip" onclick="window._switchRideshareTripType('round_trip')">Round-Trip</button>
                </div>
              </div>

              <div class="bg-white border rounded-3 p-3 mb-3 shadow-sm" id="rideshareLocationBar">
                <div class="row g-2 align-items-center small">
                  <div class="col-md-5">
                    <div class="text-muted text-uppercase fw-bold" style="font-size: 0.68rem;">Auto-Taken Pickup Location</div>
                    <div class="fw-bold text-dark text-truncate" id="rsPickupLabel">—</div>
                    <div class="text-muted font-monospace" style="font-size: 0.7rem;" id="rsPickupCoords">Resolving GPS...</div>
                  </div>
                  <div class="col-md-2 text-center">
                    <span class="badge bg-primary-subtle text-primary rounded-pill px-2 py-1" id="rsDistBadge">~ km</span>
                  </div>
                  <div class="col-md-5 text-md-end">
                    <div class="text-muted text-uppercase fw-bold" style="font-size: 0.68rem;">Auto-Taken Drop-Off Location</div>
                    <div class="fw-bold text-dark text-truncate" id="rsDropoffLabel">—</div>
                    <div class="text-muted font-monospace" style="font-size: 0.7rem;" id="rsDropoffCoords">Resolving GPS...</div>
                  </div>
                </div>
              </div>

              <div id="rideshareVehiclesBody"></div>
            </div>
            <div class="modal-footer bg-white border-top d-flex justify-content-between align-items-center flex-wrap gap-2 px-4 py-3">
              <div class="extra-small text-muted">Pickup &amp; drop-off coordinates are passed directly in the provider booking URL.</div>
              <div class="d-flex gap-2">
                <button type="button" class="btn btn-sm btn-outline-secondary rounded-pill px-3" data-bs-dismiss="modal">Close</button>
                <a href="#" target="_blank" rel="noopener noreferrer" id="rsProceedExternalBtn" class="btn btn-sm btn-success text-white fw-bold rounded-pill px-3 text-decoration-none">
                  <i class="bi bi-box-arrow-up-right me-1"></i>Open Provider Booking
                </a>
              </div>
            </div>
          </div>
        </div>
      </div>
    `;
    document.body.appendChild(wrapper.firstElementChild);
    return document.getElementById('rideshareVehiclesModal');
  }

  function _syncButtons() {
    const olaBtn = document.getElementById('rsBtnProvOla');
    const uberBtn = document.getElementById('rsBtnProvUber');
    const owBtn = document.getElementById('rsBtnOneWay');
    const rtBtn = document.getElementById('rsBtnRoundTrip');

    const isUber = _state.provider === 'uber';
    if (olaBtn && uberBtn) {
      olaBtn.className = `btn btn-sm fw-bold ${isUber ? 'btn-outline-success' : 'btn-success text-white'}`;
      uberBtn.className = `btn btn-sm fw-bold ${isUber ? 'btn-dark text-white' : 'btn-outline-dark'}`;
    }
    if (owBtn && rtBtn) {
      const isRt = _state.tripType === 'round_trip';
      owBtn.className = `btn btn-sm fw-semibold ${isRt ? 'btn-outline-primary' : 'btn-primary text-white'}`;
      rtBtn.className = `btn btn-sm fw-semibold ${isRt ? 'btn-primary text-white' : 'btn-outline-primary'}`;
    }
  }

  function _renderResults(data) {
    _state.data = data;
    const isUber = data.provider_key === 'uber';
    const isRt = _state.tripType === 'round_trip';

    const titleText = document.getElementById('rideshareTitleText');
    const subText = document.getElementById('rideshareRouteSubtitle');
    const pickupLbl = document.getElementById('rsPickupLabel');
    const pickupCrd = document.getElementById('rsPickupCoords');
    const dropLbl = document.getElementById('rsDropoffLabel');
    const dropCrd = document.getElementById('rsDropoffCoords');
    const distBadge = document.getElementById('rsDistBadge');
    const proceedBtn = document.getElementById('rsProceedExternalBtn');
    const bodyEl = document.getElementById('rideshareVehiclesBody');

    if (titleText) titleText.textContent = `${data.provider} — Available Vehicles`;
    if (subText) subText.textContent = data.notice || `${data.source} → ${data.destination}`;
    if (pickupLbl) pickupLbl.textContent = data.source;
    if (pickupCrd) pickupCrd.textContent = (data.source_lat && data.source_lon) ? `${Number(data.source_lat).toFixed(4)}, ${Number(data.source_lon).toFixed(4)}` : 'Location resolved';
    if (dropLbl) dropLbl.textContent = data.destination;
    if (dropCrd) dropCrd.textContent = (data.dest_lat && data.dest_lon) ? `${Number(data.dest_lat).toFixed(4)}, ${Number(data.dest_lon).toFixed(4)}` : 'Location resolved';
    if (distBadge) distBadge.textContent = `${data.distance_km} km · ${data.duration_text}`;

    const targetUrl = data.booking_url || _state.fallbackUrl || '#';
    if (proceedBtn) {
      proceedBtn.href = targetUrl;
      proceedBtn.className = `btn btn-sm ${isUber ? 'btn-dark' : 'btn-success'} text-white fw-bold rounded-pill px-3 text-decoration-none`;
      proceedBtn.innerHTML = `<i class="bi bi-box-arrow-up-right me-1"></i>Book on ${_esc(data.provider)} (Prefilled)`;
    }

    if (!data.eligible) {
      bodyEl.innerHTML = `
        <div class="alert alert-warning mb-0 rounded-3">
          <i class="bi bi-exclamation-triangle-fill me-2"></i>
          ${_esc(data.notice)}
        </div>
      `;
      return;
    }

    const canSelectWizard = (typeof window.selectSpecificTransit === 'function');
    const trav = Math.max(1, Number(data.travelers || _state.travelers || 2));

    bodyEl.innerHTML = (data.vehicles || []).map((v) => {
      const fare = isRt ? v.round_trip_fare : v.one_way_fare;
      const pp = isRt ? v.per_person_round_trip : v.per_person_one_way;
      const selectBtnHtml = canSelectWizard
        ? `<button type="button" class="btn btn-xs btn-outline-primary rounded-pill px-3 py-1 fw-bold" onclick="window._applyRideshareVehicle('${_esc(v.name)}', ${fare}, '${_esc(data.duration_text)}')">Apply to Plan</button>`
        : '';

      return `
        <div class="bg-white border rounded-3 p-3 mb-2 shadow-sm d-flex justify-content-between align-items-center flex-wrap gap-3">
          <div style="flex: 1 1 320px;">
            <div class="d-flex align-items-center gap-2 flex-wrap mb-1">
              <span class="fw-bold text-dark fs-6">
                <i class="bi ${isUber ? 'bi-car-front-fill text-dark' : 'bi-taxi-front-fill text-success'} me-1"></i>${_esc(v.name)}
              </span>
              <span class="badge bg-info-subtle text-info-emphasis border border-info-subtle extra-small">${_esc(v.badge)}</span>
              <span class="badge bg-success-subtle text-success extra-small">Pickup ~${v.eta_mins} mins away</span>
            </div>
            <div class="small text-secondary mb-1">
              <strong>Cars:</strong> ${_esc(v.sample_cars)} · <strong>${v.seats} Seats</strong> · ${_esc(v.luggage)}
            </div>
            <div class="extra-small text-muted">
              ${_esc(v.highlights)} · Extra: ₹${v.extra_km_rate}/km · Est. Tolls: ${_fmtINR(v.tolls_estimate)}
            </div>
          </div>
          <div class="text-end" style="min-width: 170px;">
            <div class="fs-5 fw-extrabold text-primary">${_fmtINR(fare)}</div>
            <div class="extra-small text-muted mb-2">${_fmtINR(pp)}/person (${trav} pax · ${isRt ? 'Round-Trip' : 'One-Way'})</div>
            <div class="d-flex gap-2 justify-content-end flex-wrap">
              ${selectBtnHtml}
              <a href="${_esc(v.booking_url || targetUrl)}" target="_blank" rel="noopener noreferrer" class="btn btn-xs ${isUber ? 'btn-dark' : 'btn-success'} text-white rounded-pill px-3 py-1 fw-bold text-decoration-none">
                Book <i class="bi bi-box-arrow-up-right ms-1"></i>
              </a>
            </div>
          </div>
        </div>
      `;
    }).join('');
  }

  async function _fetchAndRender() {
    _syncButtons();
    const bodyEl = document.getElementById('rideshareVehiclesBody');
    const pickupLbl = document.getElementById('rsPickupLabel');
    const dropLbl = document.getElementById('rsDropoffLabel');
    const titleText = document.getElementById('rideshareTitleText');
    const subText = document.getElementById('rideshareRouteSubtitle');

    if (titleText) titleText.textContent = _state.provider === 'uber' ? 'Uber Intercity — Fetching Vehicles...' : 'Ola Outstation — Fetching Vehicles...';
    if (subText) subText.textContent = `Automatically taking ${_state.source} → ${_state.destination}...`;
    if (pickupLbl) pickupLbl.textContent = _state.source || 'Origin';
    if (dropLbl) dropLbl.textContent = _state.destination || 'Destination';

    if (bodyEl) {
      bodyEl.innerHTML = `
        <div class="text-center py-4">
          <div class="spinner-border text-primary mb-2" role="status"></div>
          <div class="small text-muted fw-semibold">Fetching available intercity cabs from ${_esc(_state.source)} to ${_esc(_state.destination)}...</div>
        </div>
      `;
    }

    try {
      const resp = await fetch('/planner/api/transit/rideshare_vehicles', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          provider: _state.provider,
          source: _state.source,
          destination: _state.destination,
          source_lat: _state.sourceLat,
          source_lon: _state.sourceLon,
          dest_lat: _state.destLat,
          dest_lon: _state.destLon,
          travelers: _state.travelers,
          trip_type: _state.tripType,
        }),
      });
      const json = await resp.json();
      if (!resp.ok || json.error) {
        throw new Error(json.error || `HTTP ${resp.status}`);
      }
      _renderResults(json);
    } catch (err) {
      if (bodyEl) {
        bodyEl.innerHTML = `
          <div class="alert alert-danger mb-0">
            Could not fetch live vehicle estimates (${_esc(err.message)}). You can still open the prefilled provider link below.
          </div>
        `;
      }
      const proceedBtn = document.getElementById('rsProceedExternalBtn');
      if (proceedBtn && _state.fallbackUrl) proceedBtn.href = _state.fallbackUrl;
    }
  }

  window._switchRideshareProvider = function (provKey) {
    _state.provider = provKey === 'uber' ? 'uber' : 'ola';
    _fetchAndRender();
  };

  window._switchRideshareTripType = function (tripType) {
    _state.tripType = tripType === 'round_trip' ? 'round_trip' : 'one_way';
    if (_state.data) {
      _syncButtons();
      _renderResults(_state.data);
    }
  };

  window._applyRideshareVehicle = function (vehicleName, totalFare, durationText) {
    if (typeof window.selectSpecificTransit === 'function') {
      const trav = Math.max(1, Number(_state.travelers || 1));
      const perPerson = Math.round(Number(totalFare || 0) / trav);
      window.selectSpecificTransit('car', vehicleName, perPerson, durationText || '12:30', 'Driving / Cab', '');
    }
    const modalEl = document.getElementById('rideshareVehiclesModal');
    if (modalEl && typeof bootstrap !== 'undefined') {
      const inst = bootstrap.Modal.getInstance(modalEl);
      if (inst) inst.hide();
    }
  };

  window.openRideshareFetcher = function (opts) {
    const provRaw = String(opts.provider || 'ola').toLowerCase();
    _state.provider = provRaw.includes('uber') ? 'uber' : 'ola';
    _state.source = String(opts.source || '').trim() || 'Bengaluru';
    _state.destination = String(opts.destination || '').trim() || 'Chikmagalur';
    _state.sourceLat = opts.sourceLat || null;
    _state.sourceLon = opts.sourceLon || null;
    _state.destLat = opts.destLat || null;
    _state.destLon = opts.destLon || null;
    _state.travelers = Math.max(1, Number(opts.travelers || 2));
    _state.fallbackUrl = opts.fallbackUrl || '';
    _state.data = null;

    const modalEl = _ensureModal();
    if (typeof bootstrap !== 'undefined') {
      const modal = bootstrap.Modal.getOrCreateInstance(modalEl);
      modal.show();
    }
    _fetchAndRender();
  };

  window.handleRideshareButtonClick = function (event, el) {
    if (event) {
      event.preventDefault();
      event.stopPropagation();
    }
    if (!el) return false;
    const ds = el.dataset || {};
    window.openRideshareFetcher({
      provider: ds.provider || el.textContent || 'ola',
      source: ds.source || '',
      destination: ds.dest || '',
      sourceLat: ds.srcLat && ds.srcLat !== 'None' && ds.srcLat !== 'null' ? Number(ds.srcLat) : null,
      sourceLon: ds.srcLon && ds.srcLon !== 'None' && ds.srcLon !== 'null' ? Number(ds.srcLon) : null,
      destLat: ds.dstLat && ds.dstLat !== 'None' && ds.dstLat !== 'null' ? Number(ds.dstLat) : null,
      destLon: ds.dstLon && ds.dstLon !== 'None' && ds.dstLon !== 'null' ? Number(ds.dstLon) : null,
      travelers: ds.travelers ? Number(ds.travelers) : 2,
      fallbackUrl: el.getAttribute('href') || ds.url || '',
    });
    return false;
  };
})();
