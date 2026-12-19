const { test, expect } = require('@playwright/test');

test('Part 1.6 & Part 2b: Branch Reactivation Cascade & STR Edit', async ({ page }) => {
  await page.goto('/login');
  await page.locator('input').nth(0).fill('admin@autoriders.in');
  await page.locator('input').nth(1).fill('Admin@2026');
  await page.getByRole('button', { name: /sign in/i }).click();
  await page.waitForURL((u) => !u.pathname.includes('/login'), { timeout: 10000 });

  // Get API token via login
  const tok = await page.evaluate(async () => {
    const r = await fetch('http://127.0.0.1:8000/v1/admin/auth/login', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email: 'admin@autoriders.in', password: 'Admin@2026' }),
    });
    return (await r.json()).access_token;
  });

  // a. Create UITEST BRANCH R + 2 categories + 3 drivers, and UITEST EMPTY BR
  const setup = await page.evaluate(async (t) => {
    const hdr = { 'Authorization': `Bearer ${t}`, 'Content-Type': 'application/json' };
    const post = async (u, b) => (await fetch('http://127.0.0.1:8000' + u, { method: 'POST', headers: hdr, body: JSON.stringify(b) })).json();
    const put = async (u, b) => (await fetch('http://127.0.0.1:8000' + u, { method: 'PUT', headers: hdr, body: JSON.stringify(b) })).json();

    const br = await post('/v1/admin/branches', { name: 'UITEST BRANCH R', state: 'Maharashtra' });
    const brEmpty = await post('/v1/admin/branches', { name: 'UITEST EMPTY BR', state: 'Maharashtra' });
    const c1 = await post('/v1/admin/categories', { name: 'UITEST R CORP', type: 'Corporate', branch_id: br.id, working_hours_display: '9h 0m' });
    const c2 = await post('/v1/admin/categories', { name: 'UITEST R STR', type: 'STR', branch_id: br.id, reporting_from: '22:00', working_hours_display: '9h 30m' });
    const d1 = await post('/v1/admin/drivers', { name: 'UITEST R1', mobile: '9000000021', branch_id: br.id, ride_category_id: c2.id });
    const d2 = await post('/v1/admin/drivers', { name: 'UITEST R2', mobile: '9000000022', branch_id: br.id, ride_category_id: c2.id });
    const d3 = await post('/v1/admin/drivers', { name: 'UITEST R3', mobile: '9000000023', branch_id: br.id, ride_category_id: c1.id });

    // b. Manually deactivate d3 and c1 BEFORE branch deactivation
    await post(`/v1/admin/drivers/${d3.driver.id}/deactivate`, {});
    await put(`/v1/admin/categories/${c1.id}`, { is_active: false });
    return { br, brEmpty, c1, c2, d1: d1.driver, d2: d2.driver, d3: d3.driver };
  }, tok);

  // Part 2b: Test STR edit modal payload on UITEST R STR (22:00: 9.5h -> 07:30, 10h -> 08:00, 14h -> 12:00)
  await page.goto('/categories/rides');
  await page.waitForTimeout(500);
  const putPayloads = [];
  page.on('request', (req) => {
    if (req.url().includes(`/v1/admin/categories/${setup.c2.id}`) && req.method() === 'PUT') {
      putPayloads.push(JSON.parse(req.postData() || '{}'));
    }
  });
  for (const [hrs, expTo] of [['10', '08:00'], ['14', '12:00'], ['9.5', '07:30']]) {
    const row = page.locator('table tbody tr', { hasText: 'STR- UITEST R STR' }).first();
    await row.locator('button:has-text("Edit")').first().click();
    await page.waitForTimeout(200);
    const modal = page.locator('.fixed.inset-0 > div').last();
    await modal.locator('input[placeholder*="9.5 or 24" i]').first().fill(hrs);
    await modal.getByRole('button', { name: /save|update/i }).last().click();
    await page.waitForTimeout(500);
    const txt = await page.locator('table tbody tr', { hasText: 'STR- UITEST R STR' }).first().innerText();
    expect(txt.includes(expTo)).toBeTruthy();
  }
  console.log('PART 2b PUT PAYLOADS:', putPayloads.map((p) => ({ wh: p.working_hours_display, from: p.reporting_from, to: p.reporting_to })));

  // c. Deactivate UITEST BRANCH R from Branch tab
  await page.goto('/categories/branches');
  await page.waitForTimeout(500);
  page.once('dialog', (d) => d.accept());
  await page.locator('table tbody tr', { hasText: 'UITEST BRANCH R' }).first().locator('button:has-text("Deactivate")').first().click();
  await page.waitForTimeout(700);

  // d. Reactivate UITEST BRANCH R from Branch tab -> verify confirm text & restored counts toast
  let activateConfirm = '';
  page.once('dialog', (d) => { activateConfirm = d.message(); d.accept(); });
  await page.locator('table tbody tr', { hasText: 'UITEST BRANCH R' }).first().locator('button:has-text("Activate")').first().click();
  await page.waitForTimeout(700);
  const toastBody = await page.locator('body').innerText();
  console.log('PART 1d:', { activateConfirm, hasRestoredToast: /Restored 1 categories and 2 drivers/i.test(toastBody) });
  expect(/restore the categories and drivers/i.test(activateConfirm)).toBeTruthy();
  expect(/Restored 1 categories and 2 drivers/i.test(toastBody)).toBeTruthy();

  // Check UI Drivers tab (All Drivers)
  await page.goto('/drivers');
  await page.waitForTimeout(500);
  await page.locator('select').filter({ has: page.locator('option', { hasText: /All Drivers/i }) }).first().selectOption('all');
  await page.waitForTimeout(400);
  const drvSearch = page.locator('input[placeholder*="Search" i]').first();
  await drvSearch.fill('UITEST R');
  await drvSearch.press('Enter');
  await page.waitForTimeout(400);
  const r1Text = await page.locator('table tbody tr', { hasText: 'UITEST R1' }).first().innerText();
  const r2Text = await page.locator('table tbody tr', { hasText: 'UITEST R2' }).first().innerText();
  const r3Text = await page.locator('table tbody tr', { hasText: 'UITEST R3' }).first().innerText();
  console.log('PART 1d UI:', {
    r1Active: /\bActive\b/.test(r1Text),
    r2Active: /\bActive\b/.test(r2Text),
    r3Inactive: /\bInactive\b/.test(r3Text),
  });
  expect(/\bActive\b/.test(r1Text) && /\bActive\b/.test(r2Text) && /\bInactive\b/.test(r3Text)).toBeTruthy();

  // e. Edge cases: empty branch deactivate/reactivate; manual activate d1 between branch deact & react; double reactivate
  const edge = await page.evaluate(async ({ t, setup }) => {
    const hdr = { 'Authorization': `Bearer ${t}`, 'Content-Type': 'application/json' };
    const put = async (u, b) => (await fetch('http://127.0.0.1:8000' + u, { method: 'PUT', headers: hdr, body: JSON.stringify(b) })).json();
    const post = async (u, b) => (await fetch('http://127.0.0.1:8000' + u, { method: 'POST', headers: hdr, body: JSON.stringify(b) })).json();

    await put(`/v1/admin/branches/${setup.brEmpty.id}`, { is_active: false });
    const empAct = await put(`/v1/admin/branches/${setup.brEmpty.id}`, { is_active: true });

    await put(`/v1/admin/branches/${setup.br.id}`, { is_active: false });
    await post(`/v1/admin/drivers/${setup.d1.id}/activate`, {});
    const brAct1 = await put(`/v1/admin/branches/${setup.br.id}`, { is_active: true });
    const brAct2 = await put(`/v1/admin/branches/${setup.br.id}`, { is_active: true });

    // f. Driver login after reactivation
    const drvLogin = await fetch('http://127.0.0.1:8000/v1/auth/login', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ mobile: '9000000021', password: 'driver@autoriders' }),
    });
    return { empAct, brAct1, brAct2, drvLoginStatus: drvLogin.status };
  }, { t: tok, setup });
  console.log('PART 1e & 1f:', edge);
  expect(edge.drvLoginStatus).toBe(200);
  expect(edge.brAct1.restored_drivers).toBe(1); // only d2 restored since d1 was manually activated
  expect(edge.brAct2.restored_drivers).toBe(0); // idempotent second activation
});
