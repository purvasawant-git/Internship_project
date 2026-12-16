const { test, expect } = require('@playwright/test');

test('6B: Driver Tab Read and Filter', async ({ page }) => {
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

  // Login & navigate to /drivers
  await page.goto('/login');
  await page.locator('input[type="email"], input[name="email"]').first().fill('admin@autoriders.in');
  await page.locator('input[type="password"]').first().fill('Admin@2026');
  await page.getByRole('button', { name: /sign in/i }).click();
  await page.waitForURL((u) => !u.pathname.includes('/login'), { timeout: 10000 });
  const drvLoad = page.waitForResponse((r) => r.url().includes('/v1/admin/drivers') && r.status() === 200);
  await page.goto('/drivers');
  await drvLoad;
  await page.waitForTimeout(500);

  // 1. Header total & 25 rows
  const body1 = await page.locator('body').innerText();
  const rows1 = await page.locator('table tbody tr').count();
  await page.screenshot({ path: 'shots/6B-1.png', fullPage: true });
  console.log('STEP 1:', { has30Total: /30\s+total\s+drivers/i.test(body1), rows: rows1 });
  expect(rows1).toBe(25);

  // 2. Footer & Next/Previous
  const footer1 = await page.locator('body').innerText();
  const hasShowing1to25 = /Showing\s+1\s+to\s+25\s+of\s+30/i.test(footer1);
  await page.getByRole('button', { name: /next/i }).click();
  await page.waitForTimeout(500);
  const rowsP2 = await page.locator('table tbody tr').count();
  await page.screenshot({ path: 'shots/6B-2.png', fullPage: true });
  await page.getByRole('button', { name: /previous|prev/i }).click();
  await page.waitForTimeout(500);
  const rowsP1Back = await page.locator('table tbody tr').count();
  console.log('STEP 2:', { hasShowing1to25, rowsP2, rowsP1Back });
  expect(rowsP2).toBe(5);
  expect(rowsP1Back).toBe(25);

  // 3. Change Rows to 15 (smallest option in TablePagination [15, 25, 50, 100])
  const pageSizeSelect = page.locator('select').filter({ has: page.locator('option[value="15"]') }).first();
  await pageSizeSelect.selectOption('15');
  await page.waitForTimeout(500);
  const rows15 = await page.locator('table tbody tr').count();
  const body3 = await page.locator('body').innerText();
  await page.screenshot({ path: 'shots/6B-3.png', fullPage: true });
  console.log('STEP 3:', { rows15, hasShowing1to15: /Showing\s+1\s+to\s+15\s+of\s+30/i.test(body3) });
  expect(rows15).toBe(15);

  // 4. Search Dinesh + Enter -> 1 row -> clear -> mobile -> zzzz
  const searchInput = page.locator('input[placeholder*="Search" i]').first();
  await searchInput.fill('Dinesh');
  await searchInput.press('Enter');
  await page.waitForTimeout(500);
  const dineshRows = await page.locator('table tbody tr').count();
  // Click clear 'x' button or clear input
  const clearBtn = page.locator('button[aria-label*="clear" i], button[title*="clear" i]').first();
  if (await clearBtn.isVisible().catch(() => false)) {
    await clearBtn.click();
  } else {
    await searchInput.fill('');
    await searchInput.press('Enter');
  }
  await page.waitForTimeout(500);
  const clearedRows = await page.locator('table tbody tr').count();

  await searchInput.fill('9820000000');
  await searchInput.press('Enter');
  await page.waitForTimeout(500);
  const mobRows = await page.locator('table tbody tr').count();

  await searchInput.fill('zzzz');
  await searchInput.press('Enter');
  await page.waitForTimeout(500);
  const emptyText = await page.locator('body').innerText();
  await page.screenshot({ path: 'shots/6B-4.png', fullPage: true });
  console.log('STEP 4:', { dineshRows, clearedRows, mobRows, hasNoDriversFound: /no drivers found/i.test(emptyText) });

  await searchInput.fill('');
  await searchInput.press('Enter');
  await page.waitForTimeout(500);

  // 5. Status filter: Inactive -> All -> Active
  const statusSelect = page.locator('select').filter({ has: page.locator('option', { hasText: /Inactive/i }) }).first();
  await statusSelect.selectOption({ label: 'Inactive Drivers' }).catch(async () => {
    await statusSelect.selectOption('inactive');
  });
  await page.waitForTimeout(500);
  const inactiveBody = await page.locator('body').innerText();
  await statusSelect.selectOption({ label: 'All Drivers' }).catch(async () => {
    await statusSelect.selectOption('all');
  });
  await page.waitForTimeout(500);
  const allBody = await page.locator('body').innerText();
  await page.screenshot({ path: 'shots/6B-5.png', fullPage: true });
  await statusSelect.selectOption({ label: 'Active Drivers' }).catch(async () => {
    await statusSelect.selectOption('active');
  });
  await page.waitForTimeout(500);
  console.log('STEP 5:', {
    inactive0: /0\s+total\s+drivers/i.test(inactiveBody) || /no drivers found/i.test(inactiveBody),
    all30: /30\s+total\s+drivers/i.test(allBody),
  });

  // 6. Branch filter: Mumbai Central -> verify rows + categories -> back to Nationwide
  const branchSelect = page.locator('select').filter({ has: page.locator('option', { hasText: /Mumbai Central/i }) }).first();
  const mcOption = await branchSelect.locator('option', { hasText: /Mumbai Central/i }).first().getAttribute('value');
  await branchSelect.selectOption(mcOption);
  await page.waitForTimeout(500);
  const mcRows = await page.locator('table tbody tr').allInnerTexts();
  const allMcBranchAndCat = mcRows.every((r) => r.includes('Mumbai Central'));
  await page.screenshot({ path: 'shots/6B-6.png', fullPage: true });
  const firstOpt = await branchSelect.locator('option').first().getAttribute('value');
  await branchSelect.selectOption(firstOpt);
  await page.waitForTimeout(500);
  console.log('STEP 6:', { mcRowCount: mcRows.length, allMcBranchAndCat });

  // 7. Click a row -> DriverProfileModal in View mode -> close
  await page.locator('table tbody tr').first().click();
  await page.waitForTimeout(600);
  const modalText = await page.locator('body').innerText();
  await page.screenshot({ path: 'shots/6B-7.png', fullPage: true });
  await page.keyboard.press('Escape');
  await page.waitForTimeout(400);
  console.log('STEP 7:', {
    hasMobile: /\b98200\d{5}\b/.test(modalText),
    hasDL: /DL/i.test(modalText),
    hasDOB: /DOB|Date of Birth/i.test(modalText),
    hasRecentShifts: /Recent Shifts/i.test(modalText),
  });

  // 8. Refresh button
  await page.getByRole('button', { name: /refresh/i }).click();
  await page.waitForTimeout(600);
  await page.screenshot({ path: 'shots/6B-8.png', fullPage: true });
  console.log('STEP 8:', { consoleErrors, pageErrors, apiErrors });
});
