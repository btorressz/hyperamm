const assert = require('node:assert/strict');
const test = require('node:test');
const path = require('node:path');
const load = name => require(path.join(process.env.TERMINAL_TEST_BUILD, name));
const { api } = load('api/client.js');
const { checkedMarketUniverse, checkedMarketNamespacePage, checkedScopedMarketPage, marketUniverseKey,
  marketCatalogDeadline, marketResearchAvailability, matchesMarketResearchHandoff } = load('utils/marketUniverse.js');
const { researchMarketIds } = load('utils/researchMarkets.js');
const { checkedScopedObservations, compareScopedFinancial, scopedFinancialValue,
  scopedObservationCohortSize } = load('utils/marketSummaries.js');
const { researchFingerprint } = load('utils/researchFingerprint.js');

const contract_version = 'phase180b-v2';
const observed_at = '2026-11-18T20:00:00.000001Z';
const evaluated_at = '2026-11-18T20:01:00.000001Z';
const readOnly = { read_only: true, authority: 'NONE' };
const discoveryOnly = { ...readOnly, paper_research_eligible: false, execution_eligible: false };
const digest = 'a'.repeat(64);
const check = { contract_version, status: 'REFRESHED', observed_at, error: null };

function available(network = 'MAINNET') {
  const records = ['', 'abc', 'xyz'].map(dex => ({
    contract_version,
    identity: { contract_version, venue: 'HYPERLIQUID', network, dex,
      instrument_type: dex ? 'HIP3_PERP' : 'CORE_PERP', instrument_name: 'BTC' },
    source_coin: dex ? `${dex}:BTC` : 'BTC', universe_index: 0, sz_decimals: 5, listed: dex !== 'abc',
    metadata_status: 'EXCHANGE_VERIFIED',
    metadata_source: dex ? 'OFFICIAL_SDK_HIP3_META' : 'OFFICIAL_SDK_CORE_META', observed_at,
  }));
  return {
    contract_version, schema_version: 'phase181-v1', ...discoveryOnly, network, availability: 'AVAILABLE',
    catalog: { contract_version, ...readOnly, records }, catalog_fingerprint: digest,
    eligibility: records.map(({ identity, listed }) => ({
      contract_version, ...discoveryOnly, identity: structuredClone(identity), metadata_fingerprint: digest,
      evaluated_at, reason: listed ? 'DISCOVERABLE' : 'NOT_LISTED', discovery_eligible: listed,
    })),
    evaluated_at, max_age_seconds: 60, inventory: { ...check }, namespaces: records.map(({ identity }) => ({
      ...check, dex: identity.dex,
    })),
    limitations: ['METADATA_ONLY', 'NO_PAPER_RESEARCH', 'NO_EXECUTION'], error: null,
  };
}

function unavailable(error) {
  return { ...available(), availability: 'UNAVAILABLE', catalog: null, catalog_fingerprint: null,
    eligibility: [], namespaces: [], inventory: { ...check, status: 'FAILED', observed_at: null, error } };
}

test('Phase 18.1 validates a canonical catalog while keeping native selectors scoped', () => {
  const result = checkedMarketUniverse(available('TESTNET'));
  assert.deepEqual(result.catalog.records.map(row => marketUniverseKey(row.identity)), [
    'HYPERLIQUID:TESTNET:CORE_PERP::BTC', 'HYPERLIQUID:TESTNET:HIP3_PERP:abc:BTC', 'HYPERLIQUID:TESTNET:HIP3_PERP:xyz:BTC',
  ]);
  assert.equal(result.eligibility[1].reason, 'NOT_LISTED');
  assert.deepEqual(researchMarketIds, ['BTC', 'ETH', 'SOL']);
  assert.notEqual(marketUniverseKey(result.catalog.records[0].identity),
    marketUniverseKey(available().catalog.records[0].identity));
});

for (const [name, mutate] of [
  ['unknown schema', w => { w.schema_version = 'phase999'; }],
  ['old identity version', w => { w.catalog.records[0].identity.contract_version = 'phase180a-v1'; }],
  ['wrong network', w => { w.catalog.records[0].identity.network = 'TESTNET'; }],
  ['unsupported market class', w => { w.catalog.records[0].identity.instrument_type = 'SPOT'; }],
  ['Core DEX collision', w => { w.catalog.records[0].identity.dex = 'abc'; }],
  ['ambiguous namespace', w => { w.catalog.records[1].identity.dex = 'abc:xyz'; }],
  ['trailing newline in identity', w => { w.catalog.records[1].identity.instrument_name += '\n'; }],
  ['namespace/source mismatch', w => { w.catalog.records[1].source_coin = 'z:BTC'; }],
  ['wrong metadata provenance', w => { w.catalog.records[1].metadata_source = 'OFFICIAL_SDK_CORE_META'; }],
  ['nonexistent calendar day', w => { w.evaluated_at = '2026-11-31T20:00:00Z'; }],
  ['invalid fingerprint', w => { w.catalog_fingerprint = 'a'.repeat(63) + '\n'; }],
  ['forged PAPER permission', w => { w.eligibility[0].paper_research_eligible = true; }],
  ['forged execution permission', w => { w.execution_eligible = true; }],
  ['foreign eligibility row', w => { w.eligibility.reverse(); }],
  ['unordered records', w => { w.catalog.records.reverse(); }],
  ['duplicate local index', w => {
    const row = structuredClone(w.catalog.records[2]);
    row.identity.instrument_name = 'DOGE';
    row.source_coin = 'xyz:DOGE';
    w.catalog.records.push(row);
    w.eligibility.push({ ...w.eligibility[2], identity: row.identity });
  }],
  ['out-of-range index', w => { w.catalog.records[0].universe_index = 110000; }],
  ['invalid precision', w => { w.catalog.records[0].sz_decimals = 2.5; }],
  ['duplicate namespace', w => { w.namespaces.push(w.namespaces[2]); }],
  ['inconsistent namespace clock', w => { w.namespaces[0].observed_at = w.evaluated_at; }],
  ['expired microsecond timing', w => {
    w.evaluated_at = '2026-11-18T20:01:00.000002Z';
    w.eligibility.forEach(row => { row.evaluated_at = w.evaluated_at; });
  }],
]) {
  test(`Phase 18.1 rejects ${name}`, () => {
    const wire = available();
    mutate(wire);
    assert.throws(() => checkedMarketUniverse(wire), /Invalid or unsupported/);
  });
}

test('Phase 18.1 distinguishes partial, unavailable, disabled and retained stale evidence', () => {
  const partial = available();
  partial.availability = 'PARTIAL';
  partial.namespaces[1] = { ...partial.namespaces[1], status: 'FAILED', observed_at: null, error: 'MISSING_METADATA' };
  partial.catalog.records.forEach(row => { row.metadata_status = 'STALE'; });
  partial.eligibility.forEach(row => {
    if (row.discovery_eligible) row.reason = 'STALE_METADATA';
    row.discovery_eligible = false;
  });
  assert.equal(checkedMarketUniverse(partial).eligibility[0].reason, 'STALE_METADATA');
  partial.eligibility[0].discovery_eligible = true;
  assert.throws(() => checkedMarketUniverse(partial), /Invalid or unsupported/);
  assert.equal(checkedMarketUniverse(unavailable('INVALID_DATA')).catalog, null);
  assert.equal(checkedMarketUniverse({
    ...unavailable('DISABLED'), availability: 'DISABLED', inventory: null, error: 'DISABLED',
  }).availability, 'DISABLED');
});

test('Phase 18.1 API client performs only GET and validates structured error statuses', async t => {
  const signal = new AbortController().signal;
  const calls = [];
  const mock = t.mock.method(globalThis, 'fetch', (url, options) => {
    calls.push([url, options]);
    return new Response(JSON.stringify(available()));
  });
  assert.equal((await api.marketUniverse(signal)).availability, 'AVAILABLE');
  assert.deepEqual(calls, [['/api/v1/market-universe', { method: 'GET', signal, cache: 'no-store' }]]);
  for (const [code, status] of [['RATE_LIMITED', 429], ['TIMEOUT', 504], ['INVALID_DATA', 503]]) {
    mock.mock.mockImplementation(() => new Response(JSON.stringify(unavailable(code)), { status }));
    assert.equal((await api.marketUniverse()).inventory.error, code);
  }
  mock.mock.mockImplementation(() => new Response(JSON.stringify(unavailable('TIMEOUT')), { status: 200 }));
  await assert.rejects(api.marketUniverse(), /disagrees with its HTTP status/);
  mock.mock.mockImplementation(() => new Response('private proxy data', { status: 502 }));
  await assert.rejects(api.marketUniverse(), error => /unexpected status/.test(error.message) &&
    !error.message.includes('private proxy data'));
});

test('Phase 18.1 API client applies its byte limit to declared and chunked responses', async t => {
  const mock = t.mock.method(globalThis, 'fetch', () => new Response('{}', {
    headers: { 'Content-Length': '5000001' },
  }));
  await assert.rejects(api.marketUniverse(), /evidence budget/);
  mock.mock.mockImplementation(() => new Response(new ReadableStream({
    start(controller) {
      controller.enqueue(new Uint8Array(5_000_000));
      controller.enqueue(new Uint8Array(1));
      controller.close();
    },
  })));
  await assert.rejects(api.marketUniverse(), /evidence budget/);
});

test('Explorer handoff keeps same-symbol Core and HIP-3 records and networks distinct', () => {
  const catalog = available();
  catalog.eligibility[2].metadata_fingerprint = 'b'.repeat(64);
  const target = catalog.eligibility[2];
  const handoff = {
    key: marketUniverseKey(target.identity),
    catalogFingerprint: catalog.catalog_fingerprint,
    metadataFingerprint: target.metadata_fingerprint,
  };
  const now = Date.parse(catalog.evaluated_at) - 100;
  assert.equal(matchesMarketResearchHandoff(catalog, handoff, now), true);
  assert.equal(matchesMarketResearchHandoff(catalog, { ...handoff, key: marketUniverseKey(catalog.eligibility[0].identity) }, now), false);
  assert.equal(matchesMarketResearchHandoff(available('TESTNET'), handoff, now), false);
  assert.equal(matchesMarketResearchHandoff({ ...catalog, catalog_fingerprint: 'c'.repeat(64) }, handoff, now), false);
  assert.equal(matchesMarketResearchHandoff(catalog, handoff, marketCatalogDeadline(catalog)), false);
  assert.equal(marketResearchAvailability(catalog, -1, true), 'unsupported');
  assert.equal(marketResearchAvailability(catalog, 1, true), 'unsupported');
  assert.equal(marketResearchAvailability(catalog, 2, false), 'unavailable');
});

const scopedVersion = 'phase2001-v1';
const inventoryGenerationId = 'a'.repeat(32);
const marketGenerationId = 'b'.repeat(32);
const scopedFields = {
  schema_version: scopedVersion, ...discoveryOnly, network: 'MAINNET', error: null,
  status: 'PARTIAL', page_complete: true, next_cursor: null,
};
const generationFields = {
  schema_version: scopedVersion, network: 'MAINNET', inventory_generation_id: inventoryGenerationId,
  inventory_complete: false, created_at: observed_at, expires_at: evaluated_at, source_fingerprint: digest,
};

function scopedMarkets() {
  return {
    ...scopedFields, qualified_count: 1, total_count: 1,
    generation: {
      ...generationFields, generation_id: marketGenerationId,
      scope: 'NAMESPACE_METADATA', dex: 'xyz', records_complete: true, namespace_metadata_complete: true,
    },
    records: [{ metadata: available().catalog.records[2], metadata_fingerprint: digest, trading_state: 'UNKNOWN', changes: [] }],
  };
}

test('Phase 20 keeps partial inventory, namespace coverage and page completeness distinct', () => {
  const page = checkedMarketNamespacePage({
    ...scopedFields, total_count: null, qualified_count: 0, next_cursor: 'opaque-token',
    generation: {
      ...generationFields, generation_id: inventoryGenerationId,
      scope: 'NAMESPACE_INVENTORY', dex: null, records_complete: false, namespace_metadata_complete: null,
    },
    records: [{ dex: 'xyz', instrument_type: 'HIP3_PERP', provider_index: 4, status: 'AWAITING_QUALIFICATION' }],
  }, { pageSize: 1 });
  assert.equal(page.generation.inventory_complete, false);
  assert.equal(page.total_count, null);
  assert.equal(page.page_complete, true);
  assert.equal(page.next_cursor, 'opaque-token');
  const marketPage = checkedScopedMarketPage(scopedMarkets(), { dex: 'xyz', pageSize: 12, inventoryGenerationId });
  assert.equal(marketPage.status, 'PARTIAL');
  assert.equal(marketPage.generation.records_complete, true);
  assert.equal(marketPage.total_count, 1);
});

test('Phase 20 scoped pages validate exact scope and preserve generation restart evidence', () => {
  const request = { dex: 'xyz', pageSize: 12, network: 'MAINNET', inventoryGenerationId,
    expectedGenerationId: marketGenerationId };
  const page = scopedMarkets();
  for (const selection of [{ ...request, dex: '' }, { ...request, network: 'TESTNET' },
    { ...request, expectedGenerationId: inventoryGenerationId }]) {
    assert.throws(() => checkedScopedMarketPage(page, selection), /Invalid or unsupported/);
  }
  assert.throws(() => checkedScopedMarketPage({ ...page, paper_research_eligible: true }, request), /Invalid or unsupported/);
  assert.equal(checkedScopedMarketPage({
    ...page, status: 'RESTART_REQUIRED', generation: null, page_complete: false, total_count: null,
    error: 'GENERATION_EXPIRED', qualified_count: 0, records: [],
  }, request).status, 'RESTART_REQUIRED');
});

test('Phase 20 client issues an abortable, generation-bound discovery GET', async t => {
  const signal = new AbortController().signal;
  const mock = t.mock.method(globalThis, 'fetch', () => new Response(JSON.stringify(scopedMarkets())));
  const page = await api.scopedMarkets({ dex: 'xyz', pageSize: 12, inventoryGenerationId, cursor: 'opaque-token',
    expectedGenerationId: marketGenerationId }, signal);
  assert.equal(page.records[0].metadata.source_coin, 'xyz:BTC');
  const [route, init] = mock.mock.calls[0].arguments;
  const url = new URL(route, 'http://localhost');
  assert.equal(url.pathname, '/api/v1/market-universe/markets');
  assert.deepEqual(Object.fromEntries(url.searchParams), {
    page_size: '12', dex: 'xyz', inventory_generation_id: inventoryGenerationId, cursor: 'opaque-token',
    expected_generation_id: marketGenerationId,
  });
  assert.deepEqual(init, { method: 'GET', cache: 'no-store', signal });
});

test('Explorer keeps filtered matches separate from qualified and retained records', async t => {
  const wire = { ...scopedMarkets(), total_count: 200, qualified_count: 200, retained_count: 200, match_count: 1 };
  const request = { dex: 'xyz', pageSize: 12, expectedGenerationId: marketGenerationId,
    exactIdentity: 'HYPERLIQUID:MAINNET:HIP3_PERP:xyz:BTC', listing: 'LISTED', metadataStatus: 'CURRENT',
    tradingState: 'UNKNOWN', researchPayoff: 'LINEAR_HYPOTHETICAL', lifecycle: 'CHANGED',
    sort: 'SIZE_DECIMALS', direction: 'DESC', inventoryGenerationId };
  const mock = t.mock.method(globalThis, 'fetch', () => new Response(JSON.stringify(wire)));
  const page = await api.scopedMarkets(request);
  assert.equal(page.match_count, 1);
  assert.equal(page.retained_count, 200);
  const query = new URL(mock.mock.calls[0].arguments[0], 'http://localhost').searchParams;
  assert.deepEqual(Object.fromEntries(query), {
    page_size: '12', expected_generation_id: marketGenerationId, dex: 'xyz', inventory_generation_id: inventoryGenerationId,
    exact_identity: request.exactIdentity, listing: 'LISTED', metadata_status: 'CURRENT', trading_state: 'UNKNOWN',
    research_payoff: 'LINEAR_HYPOTHETICAL', lifecycle: 'CHANGED', sort: 'SIZE_DECIMALS', direction: 'DESC',
  });
  assert.throws(() => checkedScopedMarketPage({ ...wire, match_count: 201 }, request), /Invalid or unsupported/);
  assert.throws(() => checkedScopedMarketPage(wire, { ...request, exactIdentity: request.exactIdentity.toLowerCase() }),
    /Invalid or unsupported/);
});

test('Explorer retained market pages keep cross-DEX identities and bind rows to qualified scopes', () => {
  const hip = scopedMarkets();
  const core = { ...hip.records[0], metadata: available().catalog.records[0] };
  const coreGeneration = { ...hip.generation, generation_id: '3'.repeat(32), dex: '' };
  const wire = { ...hip, qualified_count: 2, total_count: null, retained_count: 2, match_count: 2,
    records: [core, ...hip.records], searched_scopes: [coreGeneration, hip.generation], generation: {
      ...hip.generation, generation_id: '4'.repeat(32), scope: 'RETAINED_MARKETS', dex: null,
      records_complete: false, namespace_metadata_complete: null,
    } };
  const request = { dex: '', coverage: 'RETAINED', pageSize: 12, inventoryGenerationId, expectedGenerationId: wire.generation.generation_id };
  assert.deepEqual(checkedScopedMarketPage(wire, request).records.map(row => row.metadata.source_coin), ['BTC', 'xyz:BTC']);
  assert.throws(() => checkedScopedMarketPage({ ...wire, searched_scopes: [hip.generation] }, request), /Invalid or unsupported/);
  assert.throws(() => checkedScopedMarketPage({ ...wire, records: [...wire.records].reverse() }, request), /Invalid or unsupported/);
  assert.deepEqual(checkedScopedMarketPage({ ...wire, records: [...wire.records].reverse() }, { ...request, direction: 'DESC' })
    .records.map(row => row.metadata.source_coin), ['xyz:BTC', 'BTC']);
});

async function scopedObservationFixture() {
  const { generation, records: [record] } = scopedMarkets();
  const { metadata } = record;
  const selection = { generation, metadata, metadataFingerprint: digest };
  const clock = '2026-11-18T20:00:03.000001Z';
  const expiry = '2026-11-18T20:00:30.000001Z';
  const version = 'phase2023-v1';
  const binding = { identity: metadata.identity, universe_index: metadata.universe_index, metadata_fingerprint: digest };
  const flags = { ...readOnly, execution_eligible: false };
  const context = {
    ...binding, ...flags, status: 'CURRENT', error: null, source: 'HYPERLIQUID_INFO_META_AND_ASSET_CTXS',
    mark_price: '1.25', oracle_price: null, previous_day_price: null, funding_rate: null, funding_interval_seconds: 3600,
    day_notional_volume: null, open_interest_base: null, mark_change_vs_previous_day_percent: null,
    price_unit: 'PROVIDER_QUOTE_PER_BASE', notional_unit: 'PROVIDER_NOTIONAL_QUOTE', open_interest_unit: 'BASE',
    funding_unit: 'RATE_PER_INTERVAL', observation_clock: 'LOCAL_RECEIPT', provider_event_at: null,
    observed_at, valid_until: expiry, limitations: ['funding:INVALID'],
    field_quality: {
      mark_price: 'CURRENT', oracle_price: 'UNAVAILABLE', previous_day_price: 'UNAVAILABLE', funding_rate: 'INVALID',
      funding_interval_seconds: 'INVALID', day_notional_volume: 'UNAVAILABLE', open_interest_base: 'UNAVAILABLE',
      mark_change_vs_previous_day_percent: 'UNAVAILABLE',
    },
  };
  const generationBinding = { generation_id: generation.generation_id, source_fingerprint: generation.source_fingerprint };
  const observation_fingerprint = await researchFingerprint({ ...context, ...generationBinding, version });
  const decision = (status, reason) => ({ status, reason, evaluated_at: clock, valid_until: expiry });
  const wire = {
    schema_version: version, network: 'MAINNET', evaluated_at: clock, ...flags,
    results: [{
      capability: {
        ...binding, ...generationBinding, schema_version: version, source_coin: metadata.source_coin,
        metadata_observed_at: observed_at, evaluated_at: clock, valid_until: generation.expires_at,
        financial_valid_until: null, limitations: [],
        readiness: {
          metadata: 'QUALIFIED', listing: 'LISTED', trading_state: 'UNKNOWN', price: 'CURRENT', funding: 'INVALID',
          precision: 'SUPPORTED', reference_units: 'PROVIDER_DENOMINATION_ONLY', collateral: 'UNRESOLVED',
          collateral_token_index: 1, margin: 'SOURCE_OBSERVED', scenario: 'REQUIRED', paper_admission: 'NOT_EVALUATED',
          operating_mode: 'DEMO_PAPER', execution_authorization: 'RESTRICTED',
          curves: { CONSTANT_PRODUCT: 'SCENARIO_REQUIRED', CONCENTRATED: 'SCENARIO_REQUIRED' },
        },
        decisions: {
          DISCOVERED: decision('AVAILABLE', 'QUALIFIED_RECORD'), OBSERVED: decision('AVAILABLE', 'CURRENT_PUBLIC_EVIDENCE'),
          PAPER_ELIGIBLE: decision('UNAVAILABLE', 'AUTHORITATIVE_CATALOG_REQUIRED'),
          OPERATIONAL_ELIGIBLE: decision('RESTRICTED', 'RESEARCH_SCOPE_ONLY'),
          VENUE_ACCEPTED: decision('RESTRICTED', 'SIGNED_VENUE_EVIDENCE_REQUIRED'),
        },
      },
      context: { ...context, observation_fingerprint }, book: null,
    }],
  };
  return { wire, selection, generationBinding, version };
}

test('Scoped observations bind to the selected market generation with independent mark and funding quality', async t => {
  const { wire, selection } = await scopedObservationFixture();
  assert.deepEqual(await checkedScopedObservations(wire, selection), wire);
  for (const mutation of [
    row => { row.capability.generation_id = inventoryGenerationId; },
    row => { row.capability.source_fingerprint = 'c'.repeat(64); },
    row => { row.context.identity.network = 'TESTNET'; },
    row => { row.context.funding_rate = '0'; },
    row => { row.context.mark_price = '2.5'; },
    row => { row.capability.decisions.VENUE_ACCEPTED.status = 'ELIGIBLE'; },
  ]) {
    const changed = structuredClone(wire);
    mutation(changed.results[0]);
    await assert.rejects(checkedScopedObservations(changed, selection), /Invalid (market observations|or unsupported market universe response)/);
  }
  const signal = new AbortController().signal;
  const mock = t.mock.method(globalThis, 'fetch', () => new Response(JSON.stringify(wire)));
  assert.deepEqual(await api.scopedObservations(selection, true, signal), wire);
  const [route, init] = mock.mock.calls[0].arguments;
  assert.equal(route, '/api/v1/market-universe/scoped-observations');
  assert.equal(init.method, 'POST');
  assert.equal(init.signal, signal);
  assert.equal(init.cache, 'no-store');
  assert.deepEqual(JSON.parse(init.body), { network: 'MAINNET', include_book: true, refresh: true,
    selections: [{ dex: 'xyz', instrument_name: 'BTC', generation_id: marketGenerationId, metadata_fingerprint: digest }] });
  mock.mock.mockImplementation(() => new Response(null, { status: 409 }));
  assert.equal(await api.scopedObservations(selection, true, signal), null);
});

test('Visible scoped observations batch bounded context selections and validate every row against its identity', async t => {
  const { wire, selection, generationBinding, version } = await scopedObservationFixture();
  const selections = await Promise.all(Array.from({ length: scopedObservationCohortSize }, async (_, index) => {
    const target = structuredClone(selection);
    const instrument_name = `BTC${index}`;
    target.metadata.identity.instrument_name = instrument_name;
    target.metadata.source_coin = `xyz:${instrument_name}`;
    target.metadata.universe_index = index;
    target.metadataFingerprint = await researchFingerprint(target.metadata);
    return target;
  }));
  const results = await Promise.all(selections.map(async ({ metadata, metadataFingerprint }) => {
    const row = structuredClone(wire.results[0]);
    const binding = { identity: metadata.identity, universe_index: metadata.universe_index,
      metadata_fingerprint: metadataFingerprint };
    Object.assign(row.capability, binding, { source_coin: metadata.source_coin });
    Object.assign(row.context, binding);
    const { observation_fingerprint, ...captured } = row.context;
    row.context.observation_fingerprint = await researchFingerprint({ ...captured, ...generationBinding, version });
    return row;
  }));
  const response = { ...wire, results };
  const mock = t.mock.method(globalThis, 'fetch', () => new Response(JSON.stringify(response)));
  assert.deepEqual(await api.scopedObservationCohort(selections, false), response);
  const body = JSON.parse(mock.mock.calls[0].arguments[1].body);
  assert.equal(body.include_book, false);
  assert.equal(body.selections.length, scopedObservationCohortSize);
  assert.equal(body.selections.at(-1).instrument_name, 'BTC11');
  assert.throws(() => api.scopedObservationCohort([...selections, selection], false), /bounded observation page/);
  assert.throws(() => api.scopedObservationCohort([selections[0], selections[0]], false), /bounded observation page/);
  assert.equal(mock.mock.calls.length, 1);
  mock.mock.mockImplementation(() => new Response(JSON.stringify({ ...wire, results: [...results].reverse() })));
  await assert.rejects(api.scopedObservationCohort(selections, false), /Invalid market observations/);
  results[0].book = {};
  mock.mock.mockImplementation(() => new Response(JSON.stringify(response)));
  await assert.rejects(api.scopedObservationCohort(selections, false), /Invalid market observations/);
});

test('Scoped financial sorting keeps invalid and expired observations after valid zeroes in either direction', async () => {
  const { wire } = await scopedObservationFixture();
  const missing = wire.results[0];
  const row = (funding_rate, valid_until) => ({
    ...missing,
    context: { ...missing.context, funding_rate, valid_until, field_quality: { ...missing.context.field_quality, funding_rate: 'CURRENT' } },
  });
  const now = Date.parse('2026-11-18T20:00:10Z');
  const current = deadline => Date.parse(deadline) > now;
  const cutoff = missing.context.valid_until;
  const zero = row('0', cutoff);
  const positive = row('0.000000000000000001', cutoff);
  const expired = row('0.000000000000000002', '2026-11-18T20:00:09Z');
  assert.equal(scopedFinancialValue(expired, 'funding_rate', current), null);
  assert.equal(scopedFinancialValue(missing, 'funding_rate', current), null);
  assert.equal(scopedFinancialValue(zero, 'funding_rate', current), '0');
  assert.deepEqual([missing, positive, expired, zero].sort((a, b) =>
    compareScopedFinancial(a, b, 'funding_rate', 'ASC', current)), [zero, positive, missing, expired]);
  assert.deepEqual([expired, zero, missing, positive].sort((a, b) =>
    compareScopedFinancial(a, b, 'funding_rate', 'DESC', current)), [positive, zero, expired, missing]);
});
