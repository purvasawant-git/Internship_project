const { test, expect } = require('@playwright/test');
const fs = require('fs');
const path = require('path');

test('6F: RBAC as Branch Admin', async ({ page }) => {
  const consoleErrors = [];
  const pageErrors = [];
  const apiErrors = [];

  page.on('console', (msg) => {
    if (msg.type() === 'error') consoleErrors.push(msg.text());
  });
  page.on('pageerror', (err) => pageErrors.push(err.message));
  page.on('response', async (res) => {
    if (res.url().includes('/v1/') && res.status() >= 400) {
      let body = '';
      try { body = (await res.text()).slice(0, 200); } catch {}
      apiErrors.push(`${res.request().method()} ${res.url()} -> ${res.status()} ${body}`);
    }
  });

  // 1. Login as super admin, go to /drivers, Logout -> /login, try /drivers -> /login
  await page.goto('/login');
  await page.locator('input').nth(0).fill('admin@autoriders.in');
  await page.locator('input').nth(1).fill('Admin@2026');
  await page.getByRole('button', { name: /sign in/i }).click();
  await page.waitForURL((u) => !u.pathname.includes('/login'), { timeout: 10000 });
  await page.goto('/drivers');
  await page.waitForTimeout(400);
  await page.getByRole('button', { name: /logout/i }).click();
  await page.waitForURL('**/login**', { timeout: 10000 });
  await page.goto('/drivers');
  await page.waitForURL('**/login**', { timeout: 10000 });
  await page.screenshot({ path: 'shots/6F-1.png', fullPage: true });
  console.log('STEP 1:', { urlAfterLogoutAndDrivers: page.url() });
  expect(page.url()).toContain('/login');

  // 2. Login as uitest_ba -> blocking Change Password modal (if must_change_password) -> change password
  const statePath = path.join(__dirname, 'state.json');
  const st = JSON.parse(fs.readFileSync(statePath, 'utf8'));
  const curPw = st.uitest_ba?.password || 'Password@123';
  await page.locator('input').nth(0).fill('uitest_ba@autoriders.in');
  await page.locator('input').nth(1).fill(curPw);
  await page.getByRole('button', { name: /sign in/i }).click();
  await page.waitForTimeout(1000);

  const cpModal = page.locator('.fixed.inset-0 > div').last();
  const cpVisible = await cpModal.isVisible().catch(() => false);
  await page.screenshot({ path: 'shots/6F-2.png', fullPage: true });
  console.log('STEP 2 (Change Password modal):', { cpVisible });
  if (cpVisible) {
    const pwInputs = cpModal.locator('input[type="password"]');
    const pwCnt = await pwInputs.count();
    if (pwCnt >= 3) {
      await pwInputs.nth(0).fill(curPw);
      await pwInputs.nth(1).fill('Password@456');
      await pwInputs.nth(2).fill('Password@456');
    } else if (pwCnt === 2) {
      await pwInputs.nth(0).fill('Password@456');
      await pwInputs.nth(1).fill('Password@456');
    }
    await cpModal.getByRole('button', { name: /update|change|save|submit/i }).first().click();
    await page.waitForTimeout(800);
    st.uitest_ba.password = 'Password@456';
    fs.writeFileSync(statePath, JSON.stringify(st, null, 2));
  }

  // 3. Check UI RBAC on /drivers & /categories/branches redirect
  const drvLoad = page.waitForResponse((r) => r.url().includes('/v1/admin/drivers') && r.status() === 200);
  await page.goto('/drivers');
  await drvLoad;
  await page.waitForTimeout(500);

  const branchTabVisible = await page.getByRole('link', { name: /Branch Category/i }).isVisible().catch(() => false);
  const adminsTabVisible = await page.getByRole('link', { name: /^Admins$/i }).isVisible().catch(() => false);
  const brFilter = page.locator('select').filter({ has: page.locator('option', { hasText: /Mumbai Central/i }) }).first();
  const brLocked = await brFilter.isDisabled().catch(() => false);
  const drvRows = await page.locator('table tbody tr').allInnerTexts();
  const allMumbai = drvRows.every((r) => r.includes('Mumbai Central'));
  await page.screenshot({ path: 'shots/6F-3.png', fullPage: true });

  // Direct navigation to /categories/branches -> should redirect to /categories/rides
  await page.goto('/categories/branches');
  await page.waitForTimeout(600);
  const redirectedUrl = page.url();
  const catRows = await page.locator('table tbody tr').allInnerTexts();
  const allCatMumbai = catRows.every((r) => r.includes('Mumbai Central'));

  console.log('STEP 3:', {
    branchTabVisible,
    adminsTabVisible,
    brLocked,
    drvCount: drvRows.length,
    allMumbai,
    redirectedUrl,
    catCount: catRows.length,
    allCatMumbai,
  });
  expect(branchTabVisible).toBe(false);
  expect(brLocked).toBe(true);
  expect(allMumbai).toBe(true);
  expect(redirectedUrl).toContain('/categories/rides');

  // 4. API checks from uitest_ba session
  const apiResults = await page.evaluate(async (pw) => {
    const lr = await fetch('http://127.0.0.1:8000/v1/admin/auth/login', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email: 'uitest_ba@autoriders.in', password: pw }),
    });
    const tok = (await lr.json()).access_token;
    const hdr = { 'Authorization': `Bearer ${tok}`, 'Content-Type': 'application/json' };
    const r1 = await fetch('http://127.0.0.1:8000/v1/admin/drivers/2', { headers: hdr });
    const r2 = await fetch('http://127.0.0.1:8000/v1/admin/drivers/42', { headers: hdr });
    const r3 = await fetch('http://127.0.0.1:8000/v1/admin/drivers', {
      method: 'POST', headers: hdr,
      body: JSON.stringify({ name: 'UITEST HACK', mobile: '9000000098', branch_id: 2, ride_category_id: 3 }),
    });
    const r4 = await fetch('http://127.0.0.1:8000/v1/admin/drivers/2', {
      method: 'PATCH', headers: hdr,
      body: JSON.stringify({ name: 'HACK' }),
    });
    return { get_b2: r1.status, get_d42: r2.status, post_b2: r3.status, patch_b2: r4.status };
  }, st.uitest_ba.password);
  console.log('STEP 4 (API RBAC):', apiResults);
  expect([403, 404]).toContain(apiResults.get_b2);
  expect([403, 404]).toContain(apiResults.get_d42);
  expect([403, 404]).toContain(apiResults.post_b2);
  expect([403, 404]).toContain(apiResults.patch_b2);

  // 5. Logout, log back in as super admin
  await page.getByRole('button', { name: /logout/i }).click();
  await page.waitForURL('**/login**', { timeout: 10000 });
  await page.locator('input').nth(0).fill('admin@autoriders.in');
  await page.locator('input').nth(1).fill('Admin@2026');
  await page.getByRole('button', { name: /sign in/i }).click();
  await page.waitForURL((u) => !u.pathname.includes('/login'), { timeout: 10000 });
  await page.screenshot({ path: 'shots/6F-5.png', fullPage: true });
  console.log('STEP 5:', { loggedBackInUrl: page.url(), consoleErrors, pageErrors });
});
