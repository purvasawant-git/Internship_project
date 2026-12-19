const { test, expect } = require('@playwright/test');
const fs = require('fs');

test('6D: Admins Tab', async ({ page }) => {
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

  await page.goto('/login');
  await page.locator('input').nth(0).fill('admin@autoriders.in');
  await page.locator('input').nth(1).fill('Admin@2026');
  await page.getByRole('button', { name: /sign in/i }).click();
  await page.waitForURL((u) => !u.pathname.includes('/login'), { timeout: 10000 });

  const admLoad = page.waitForResponse((r) => r.url().includes('/v1/admin/admins') && r.status() === 200);
  await page.goto('/admins');
  await admLoad;
  await page.waitForTimeout(500);

  // 1. List loads, "You" badge, colored role pill, search/status/branch filters
  const body1 = await page.locator('body').innerText();
  const hasYou = /\bYou\b/.test(body1);
  const hasSuperRole = /super_admin|Super Admin/i.test(body1);
  await page.screenshot({ path: 'shots/6D-1.png', fullPage: true });
  console.log('STEP 1:', { hasYou, hasSuperRole, rows: await page.locator('table tbody tr').count() });
  expect(hasYou).toBeTruthy();

  // 2. Add Admin validation: gmail.com -> domain error, short password -> error, branch_admin no branch -> error
  await page.getByRole('button', { name: /add admin/i }).click();
  await page.waitForTimeout(300);
  const modal = page.locator('.fixed.inset-0 > div').last();

  const nameIn = modal.locator('input[placeholder*="Priya" i]').first();
  const emailIn = modal.locator('input[placeholder*="autorider" i]').first();
  const pwIn = modal.locator('input[placeholder*="8 characters" i]').first();
  const createBtn = modal.getByRole('button', { name: /create admin/i }).first();

  await nameIn.fill('UITEST Bad');
  await emailIn.fill('bad@gmail.com');
  await pwIn.fill('Password@123');
  await createBtn.click();
  await page.waitForTimeout(400);
  const errGmail = await modal.innerText();
  const hasGmailErr = /autorider|domain/i.test(errGmail);

  await emailIn.fill('uitest_ba@autoriders.in');
  await pwIn.fill('123');
  await createBtn.click();
  await page.waitForTimeout(400);
  const errPw = await modal.innerText();
  const hasPwErr = /8 char|password/i.test(errPw);

  await pwIn.fill('Password@123');
  await modal.getByRole('button', { name: /^clear$/i }).click();
  await createBtn.click();
  await page.waitForTimeout(400);
  const errNoBranch = await modal.innerText();
  const hasNoBranchErr = /branch/i.test(errNoBranch);
  await page.screenshot({ path: 'shots/6D-2.png', fullPage: true });
  console.log('STEP 2:', { hasGmailErr, hasPwErr, hasNoBranchErr });
  expect(hasGmailErr && hasPwErr && hasNoBranchErr).toBeTruthy();

  // 3. Create UITEST Branch Admin scoped to Mumbai Central (branch 1) ONLY, NO category scope
  await nameIn.fill('UITEST Branch Admin');
  await modal.getByText('Mumbai Central', { exact: true }).first().click();
  await createBtn.click();
  await page.waitForTimeout(800);
  const afterCreateText = await page.locator('body').innerText();
  await page.screenshot({ path: 'shots/6D-3.png', fullPage: true });
  console.log('STEP 3:', { hasNewAdmin: afterCreateText.includes('uitest_ba@autoriders.in') });
  expect(afterCreateText.includes('uitest_ba@autoriders.in')).toBeTruthy();

  // 4. Open UITEST Branch Admin in View mode -> Edit: change branch scope & permissions auto-tick -> Save -> restore to Mumbai Central only
  await page.locator('table tbody tr', { hasText: 'uitest_ba@autoriders.in' }).first().click();
  await page.waitForTimeout(500);
  const profModal = page.locator('.fixed.inset-0 > div').last();
  await profModal.locator('button:has-text("Edit")').first().click();
  await page.waitForTimeout(300);

  // Add Pune Hinjewadi scope temporarily
  const puneCb = profModal.locator('label', { hasText: /Pune Hinjewadi/i }).locator('input[type="checkbox"]').first();
  if (await puneCb.count()) await puneCb.check();
  await profModal.getByRole('button', { name: /save/i }).first().click();
  await page.waitForTimeout(600);
  await page.screenshot({ path: 'shots/6D-4.png', fullPage: true });

  // Restore to Mumbai Central only
  if (await profModal.locator('button:has-text("Edit")').count()) {
    await profModal.locator('button:has-text("Edit")').first().click();
    await page.waitForTimeout(200);
  }
  if (await puneCb.count()) await puneCb.uncheck();
  await profModal.getByRole('button', { name: /save/i }).first().click();
  await page.waitForTimeout(500);
  await page.keyboard.press('Escape');
  await page.waitForTimeout(300);

  // 5. Deactivate & Activate UITEST Branch Admin; verify "You" row has no deactivate button
  const youRow = page.locator('table tbody tr', { hasText: 'admin@autoriders.in' }).first();
  const youDeactBtn = youRow.locator('button[title*="Deactivate" i], button:has-text("Deactivate")').first();
  const youDeactDisabled = (await youDeactBtn.count()) === 0 || (await youDeactBtn.isDisabled());

  const baRow = page.locator('table tbody tr', { hasText: 'uitest_ba@autoriders.in' }).first();
  page.once('dialog', (d) => d.accept());
  await baRow.locator('button[title*="Deactivate" i], button:has-text("Deactivate")').first().click();
  await page.waitForTimeout(600);

  const statusSel = page.locator('select').filter({ has: page.locator('option', { hasText: /Inactive/i }) }).first();
  await statusSel.selectOption('inactive');
  await page.waitForTimeout(500);
  const inactCount = await page.locator('table tbody tr', { hasText: 'uitest_ba@autoriders.in' }).count();
  page.once('dialog', (d) => d.accept());
  await page.locator('table tbody tr', { hasText: 'uitest_ba@autoriders.in' }).first().locator('button[title*="Activate" i], button:has-text("Activate")').first().click();
  await page.waitForTimeout(600);
  await statusSel.selectOption('active');
  await page.waitForTimeout(500);
  await page.screenshot({ path: 'shots/6D-5.png', fullPage: true });
  console.log('STEP 5:', { youDeactDisabled, inactCount });
  expect(youDeactDisabled).toBeTruthy();
  expect(inactCount).toBe(1);

  // 6. Export CSV
  const [download] = await Promise.all([
    page.waitForEvent('download'),
    page.getByRole('button', { name: /export/i }).click(),
  ]);
  const csvLines = fs.readFileSync(await download.path(), 'utf8').trim().split(/\r?\n/);
  await page.screenshot({ path: 'shots/6D-6.png', fullPage: true });
  console.log('STEP 6:', { filename: download.suggestedFilename(), csvLines: csvLines.length, header: csvLines[0] });
  expect(csvLines.length).toBeGreaterThanOrEqual(2);

  // 7. Transfer Ownership modal -> same email error -> close (DO NOT confirm)
  const toBtn = page.getByRole('button', { name: /transfer ownership/i });
  await toBtn.click();
  await page.waitForTimeout(400);
  const toModal = page.locator('.fixed.inset-0 > div').last();
  await toModal.locator('input[type="email"], input').first().fill('admin@autoriders.in');
  await toModal.getByRole('button', { name: /next|continue|verify/i }).first().click().catch(() => {});
  await page.waitForTimeout(400);
  await page.screenshot({ path: 'shots/6D-7.png', fullPage: true });
  await page.keyboard.press('Escape');
  await page.waitForTimeout(300);

  console.log('SUMMARY:', { consoleErrors, pageErrors, apiErrors });
});
