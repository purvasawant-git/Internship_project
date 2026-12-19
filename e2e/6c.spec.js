const { test, expect } = require('@playwright/test');
const fs = require('fs');
const path = require('path');

test('6C: Driver Tab Write Actions', async ({ page }) => {
  const statePath = path.join(__dirname, 'state.json');
  const state = JSON.parse(fs.readFileSync(statePath, 'utf8'));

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

  // Login & open /drivers
  await page.goto('/login');
  await page.locator('input').nth(0).fill('admin@autoriders.in');
  await page.locator('input').nth(1).fill('Admin@2026');
  await page.getByRole('button', { name: /sign in/i }).click();
  await page.waitForURL((u) => !u.pathname.includes('/login'), { timeout: 10000 });

  const drvLoad = page.waitForResponse((r) => r.url().includes('/v1/admin/drivers') && r.status() === 200);
  await page.goto('/drivers');
  await drvLoad;
  await page.waitForTimeout(400);

  // 1. Add Driver: empty -> error, invalid mobile -> error, pick UITEST DEPOT -> category dropdown + read-only duty hours
  await page.getByRole('button', { name: /add driver/i }).click();
  await page.waitForTimeout(300);
  const modal = page.locator('.fixed.inset-0 > div').last();
  await modal.getByRole('button', { name: /register driver|add driver|save/i }).click();
  await page.waitForTimeout(200);
  const nameMissing = await modal.locator('input').nth(0).evaluate((el) => el.validity.valueMissing);
  expect(nameMissing).toBe(true);
  expect(await modal.isVisible()).toBeTruthy();

  await modal.locator('input').nth(0).fill('UITEST Driver One');
  await modal.locator('input').nth(1).fill('1234567890');
  await modal.getByRole('button', { name: /register driver|add driver|save/i }).click();
  await page.waitForTimeout(200);
  const errMob = await modal.innerText();
  expect(/10-digit|starting with 6-9/i.test(errMob)).toBeTruthy();

  await modal.locator('input').nth(1).fill('9000000011');
  const brSelect = modal.locator('select').first();
  await brSelect.selectOption(String(state.uitest_branch_id));
  await page.waitForTimeout(500);
  const catOptions = await modal.locator('select').nth(1).locator('option').allInnerTexts();
  await page.screenshot({ path: 'shots/6C-1.png', fullPage: true });
  console.log('STEP 1:', { catOptions, hasOnlyUitestCat: catOptions.length === 1 && catOptions[0].includes('UITEST') });
  expect(catOptions.some((c) => c.includes('UITEST'))).toBeTruthy();

  // 2b. Intercept POST to send category from another branch (id=1) -> 400 error & modal stays open
  await page.route('**/v1/admin/drivers', async (route) => {
    if (route.request().method() === 'POST') {
      const postData = JSON.parse(route.request().postData() || '{}');
      postData.ride_category_id = 1;
      await route.continue({ postData: JSON.stringify(postData) });
    } else {
      await route.continue();
    }
  });
  await modal.getByRole('button', { name: /register driver|add driver|save/i }).click();
  await page.waitForTimeout(500);
  const errMismatchCreate = await modal.innerText();
  await page.screenshot({ path: 'shots/6C-2b.png', fullPage: true });
  await page.unroute('**/v1/admin/drivers');
  console.log('STEP 2b (Create mismatch):', { modalOpen: await modal.isVisible(), hasCatErr: /does not belong to the selected branch/i.test(errMismatchCreate) });
  expect(await modal.isVisible()).toBeTruthy();
  expect(/does not belong to the selected branch/i.test(errMismatchCreate)).toBeTruthy();

  // 2. Create UITEST Driver One cleanly
  await modal.getByRole('button', { name: /register driver|add driver|save/i }).click();
  await page.waitForTimeout(800);
  const bodyAfterCreate = await page.locator('body').innerText();
  expect(/driver@autoriders/i.test(bodyAfterCreate)).toBeTruthy();

  const searchIn = page.locator('input[placeholder*="Search" i]').first();
  await searchIn.fill('UITEST');
  await searchIn.press('Enter');
  await page.waitForTimeout(500);
  const uitestRows = await page.locator('table tbody tr').count();
  await page.screenshot({ path: 'shots/6C-2.png', fullPage: true });
  console.log('STEP 2:', { uitestRows });
  expect(uitestRows).toBe(1);

  // 3. Duplicate mobile -> red error inside modal & stays open
  await page.getByRole('button', { name: /add driver/i }).click();
  await page.waitForTimeout(300);
  const modalDup = page.locator('.fixed.inset-0 > div').last();
  await modalDup.locator('input').nth(0).fill('UITEST DUP');
  await modalDup.locator('input').nth(1).fill('9000000011');
  await modalDup.locator('select').first().selectOption(String(state.uitest_branch_id));
  await page.waitForTimeout(400);
  await modalDup.getByRole('button', { name: /register driver|add driver|save/i }).click();
  await page.waitForTimeout(500);
  const dupText = await modalDup.innerText();
  await page.screenshot({ path: 'shots/6C-3.png', fullPage: true });
  console.log('STEP 3 (Dup):', { modalOpen: await modalDup.isVisible(), hasDupErr: /already exists/i.test(dupText) });
  expect(await modalDup.isVisible()).toBeTruthy();
  expect(/already exists/i.test(dupText)).toBeTruthy();
  await modalDup.getByRole('button', { name: /close/i }).first().click().catch(async () => { await page.keyboard.press('Escape'); });
  await page.waitForTimeout(300);

  // 4 & 5. Edit UITEST Driver One (test Edit mismatch intercept first, then edit name, DL, DL expiry, DOB, mobile)
  await page.locator('table tbody tr').first().click();
  await page.waitForTimeout(600);
  const profModal = page.locator('.fixed.inset-0 > div').last();
  await profModal.locator('button:has-text("Edit")').first().click();
  await page.waitForTimeout(300);

  // Edit mismatch intercept
  await page.route('**/v1/admin/drivers/*', async (route) => {
    if (route.request().method() === 'PATCH') {
      const pd = JSON.parse(route.request().postData() || '{}');
      pd.ride_category_id = 1;
      await route.continue({ postData: JSON.stringify(pd) });
    } else {
      await route.continue();
    }
  });
  await profModal.getByRole('button', { name: /save changes/i }).click();
  await page.waitForTimeout(500);
  console.log('STEP 4 (Edit mismatch):', { modalOpen: await profModal.isVisible() });
  expect(await profModal.isVisible()).toBeTruthy();
  await page.unroute('**/v1/admin/drivers/*');

  // Fill updated fields
  await profModal.locator('input').nth(0).fill('uitest driver one edited');
  const mobInput = profModal.locator('input[value="9000000011"]');
  if (await mobInput.count()) {
    await mobInput.fill('9000000012');
  }
  const dlInput = profModal.locator('input[placeholder*="MH-01" i]').first();
  await dlInput.fill('MH01UI2026');
  const dateInputs = profModal.locator('input[type="date"]');
  await dateInputs.nth(0).fill('2031-12-31'); // DL Expiry Date
  await dateInputs.nth(1).fill('1990-05-15'); // Date of Birth

  await profModal.getByRole('button', { name: /save changes/i }).click();
  await page.waitForTimeout(700);
  const viewAfterEdit = await profModal.innerText();
  await page.screenshot({ path: 'shots/6C-4.png', fullPage: true });
  console.log('STEP 4 & 5:', {
    hasUpper: viewAfterEdit.includes('UITEST DRIVER ONE EDITED'),
    hasDL: viewAfterEdit.includes('MH01UI2026'),
  });

  // 6. Reset Password
  page.once('dialog', (d) => d.accept());
  await profModal.getByRole('button', { name: /reset password/i }).click();
  await page.waitForTimeout(600);
  await page.screenshot({ path: 'shots/6C-6.png', fullPage: true });
  await page.keyboard.press('Escape');
  await page.waitForTimeout(300);

  // 7. Deactivate -> Inactive filter -> Activate
  page.once('dialog', (d) => d.accept());
  const rowBtnDeact = page.locator('table tbody tr').first().locator('button[title*="Deactivate" i], button:has-text("Deactivate")').first();
  await rowBtnDeact.click();
  await page.waitForTimeout(600);
  const statusSelect = page.locator('select').filter({ has: page.locator('option', { hasText: /Inactive/i }) }).first();
  await statusSelect.selectOption('inactive');
  await page.waitForTimeout(500);
  const inactRows = await page.locator('table tbody tr').count();
  expect(inactRows).toBe(1);

  page.once('dialog', (d) => d.accept());
  const rowBtnAct = page.locator('table tbody tr').first().locator('button[title*="Activate" i], button:has-text("Activate")').first();
  await rowBtnAct.click();
  await page.waitForTimeout(600);
  await statusSelect.selectOption('active');
  await page.waitForTimeout(500);
  await page.screenshot({ path: 'shots/6C-7.png', fullPage: true });
  console.log('STEP 7:', { inactRows, activeBack: await page.locator('table tbody tr').count() });

  // 8. Export CSV with branch filter set to UITEST DEPOT
  await searchIn.fill('');
  await searchIn.press('Enter');
  await page.waitForTimeout(400);
  const branchFilter = page.locator('select').filter({ has: page.locator('option', { hasText: /UITEST DEPOT/i }) }).first();
  await branchFilter.selectOption(String(state.uitest_branch_id));
  await page.waitForTimeout(500);

  const [download] = await Promise.all([
    page.waitForEvent('download'),
    page.getByRole('button', { name: /export/i }).click(),
  ]);
  const dlPath = await download.path();
  const csvContent = fs.readFileSync(dlPath, 'utf8').trim().split(/\r?\n/);
  await page.screenshot({ path: 'shots/6C-8.png', fullPage: true });
  console.log('STEP 8:', { filename: download.suggestedFilename(), csvLines: csvContent.length, header: csvContent[0] });
  expect(csvContent.length).toBe(2); // header + 1 driver

  console.log('SUMMARY:', { consoleErrors, pageErrors, apiErrors });
});
