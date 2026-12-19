const { test, expect } = require('@playwright/test');
const fs = require('fs');

test('6E: Ride Category and Branch Category Tabs', async ({ page }) => {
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

  // 1. Ride Category list loads
  const catLoad = page.waitForResponse((r) => r.url().includes('/v1/admin/categories') && r.status() === 200);
  await page.goto('/categories/rides');
  await catLoad;
  await page.waitForTimeout(500);
  const body1 = await page.locator('body').innerText();
  const hasBadges = /Corporate/i.test(body1) && /STR/i.test(body1);
  const searchIn = page.locator('input[placeholder*="Search" i]').first();
  await searchIn.fill('UITEST');
  await page.waitForTimeout(300);
  const searchRows = await page.locator('table tbody tr').count();
  await searchIn.fill('');
  await page.waitForTimeout(300);
  await page.screenshot({ path: 'shots/6E-1.png', fullPage: true });
  console.log('STEP 1:', { hasBadges, searchRows, totalRows: await page.locator('table tbody tr').count() });
  expect(hasBadges).toBeTruthy();

  // 2. Add Category -> Corporate
  await page.getByRole('button', { name: /add category/i }).click();
  await page.waitForTimeout(300);
  const modal = page.locator('.fixed.inset-0 > div').last();
  await modal.getByText('Corporate', { exact: false }).first().click();
  await modal.getByRole('button', { name: /continue/i }).click();
  await page.waitForTimeout(300);
  const brSel = modal.locator('select').filter({ has: page.locator('option', { hasText: /UITEST DEPOT/i }) }).first();
  const uitestBrVal = await brSel.locator('option', { hasText: /UITEST DEPOT/i }).first().getAttribute('value');
  await brSel.selectOption(uitestBrVal);
  const corpNameIn = modal.locator('input[type="text"]').first();
  if (await corpNameIn.isVisible().catch(() => false) && !(await corpNameIn.isDisabled())) {
    await corpNameIn.fill('UITEST CORP CAT');
  }
  const whIn = modal.locator('input[type="number"], input[placeholder*="9.5" i], input[placeholder*="hours" i]').first();
  await whIn.fill('9.5');
  await modal.getByRole('button', { name: /create|save|submit/i }).last().click();
  await page.waitForTimeout(700);
  await page.screenshot({ path: 'shots/6E-2.png', fullPage: true });
  console.log('STEP 2: Corporate category created');

  // 3. Add Category -> STR ("UITEST CLIENT TWO", 22:00, 9.5h -> 07:30, 2 allowance rows, 1 blank)
  await page.getByRole('button', { name: /add category/i }).click();
  await page.waitForTimeout(300);
  const modal3 = page.locator('.fixed.inset-0 > div').last();
  await modal3.getByText('STR', { exact: false }).first().click();
  await modal3.getByRole('button', { name: /continue/i }).click();
  await page.waitForTimeout(300);
  const brSel3 = modal3.locator('select').filter({ has: page.locator('option', { hasText: /UITEST DEPOT/i }) }).first();
  await brSel3.selectOption(uitestBrVal);
  await modal3.locator('input[placeholder*="client" i], input[type="text"]').first().fill('UITEST CLIENT TWO');
  const timeIn = modal3.locator('input[type="time"]').first();
  if (await timeIn.count()) await timeIn.fill('22:00');
  const whIn3 = modal3.locator('input[type="number"], input[placeholder*="9.5" i], input[placeholder*="hours" i]').first();
  await whIn3.fill('9.5');
  // Add 2 allowance rows if button exists
  const addAllowBtn = modal3.getByRole('button', { name: /add allowance/i });
  if (await addAllowBtn.isVisible().catch(() => false)) {
    await addAllowBtn.click();
    await addAllowBtn.click();
    const allowInputs = modal3.locator('input[placeholder*="name" i], input[placeholder*="allowance" i]');
    if (await allowInputs.count() >= 1) await allowInputs.first().fill('Night');
    const amtInputs = modal3.locator('input[placeholder*="amount" i], input[type="number"]');
    if (await amtInputs.count() >= 2) await amtInputs.nth(1).fill('200');
  }
  await modal3.getByRole('button', { name: /create|save|submit/i }).last().click();
  await page.waitForTimeout(700);
  const body3 = await page.locator('body').innerText();
  await page.screenshot({ path: 'shots/6E-3.png', fullPage: true });
  console.log('STEP 3:', { hasStrTwo: body3.includes('STR- UITEST CLIENT TWO'), has0730: body3.includes('07:30') });
  expect(body3.includes('STR- UITEST CLIENT TWO')).toBeTruthy();

  // 4. Edit STR- UITEST CLIENT TWO (hours 9.5 -> 10 => 08:00)
  const strRow = page.locator('table tbody tr', { hasText: 'STR- UITEST CLIENT TWO' }).first();
  await strRow.locator('button[title*="Edit" i], button:has-text("Edit")').first().click();
  await page.waitForTimeout(400);
  const editModal = page.locator('.fixed.inset-0 > div').last();
  const whEdit = editModal.locator('input[type="number"], input[placeholder*="hours" i]').first();
  await whEdit.fill('10');
  await editModal.getByRole('button', { name: /save|update/i }).last().click();
  await page.waitForTimeout(700);
  const body4 = await page.locator('body').innerText();
  await page.screenshot({ path: 'shots/6E-4.png', fullPage: true });
  console.log('STEP 4:', { has0800: body4.includes('08:00') });

  // 5. Branch Category tab: duplicate "uitest depot" -> error; add "uitest annex" -> "UITEST ANNEX"
  await page.goto('/categories/branches');
  await page.waitForTimeout(600);
  await page.getByRole('button', { name: /add branch/i }).click();
  await page.waitForTimeout(300);
  const brModal = page.locator('.fixed.inset-0 > div').last();
  await brModal.locator('input[type="text"]').first().fill('uitest depot');
  await brModal.getByRole('button', { name: /create|save|add/i }).last().click();
  await page.waitForTimeout(400);
  const dupBrText = await page.locator('body').innerText();
  const hasDupBrErr = /already exists/i.test(dupBrText);

  await brModal.locator('input[type="text"]').first().fill('uitest annex');
  await brModal.getByRole('button', { name: /create|save|add/i }).last().click();
  await page.waitForTimeout(700);
  const body5 = await page.locator('body').innerText();
  await page.screenshot({ path: 'shots/6E-5.png', fullPage: true });
  console.log('STEP 5:', { hasDupBrErr, hasAnnex: body5.includes('UITEST ANNEX') });
  expect(hasDupBrErr).toBeTruthy();
  expect(body5.includes('UITEST ANNEX')).toBeTruthy();

  // 6. Cascade check: Deactivate UITEST DEPOT -> verify driver 42 & categories Inactive -> Reactivate UITEST DEPOT
  let confirmMsg = '';
  page.once('dialog', (d) => { confirmMsg = d.message(); d.accept(); });
  const uitestBrRow = page.locator('table tbody tr', { hasText: 'UITEST DEPOT' }).first();
  await uitestBrRow.locator('button[title*="Deactivate" i], button:has-text("Deactivate")').first().click();
  await page.waitForTimeout(800);

  // Check Drivers tab (All Drivers)
  await page.goto('/drivers');
  await page.waitForTimeout(500);
  const stSel = page.locator('select').filter({ has: page.locator('option', { hasText: /All Drivers/i }) }).first();
  await stSel.selectOption('all');
  await page.waitForTimeout(400);
  const drvSearch = page.locator('input[placeholder*="Search" i]').first();
  await drvSearch.fill('UITEST');
  await drvSearch.press('Enter');
  await page.waitForTimeout(400);
  const drvRowText = await page.locator('table tbody tr').first().innerText();
  await page.screenshot({ path: 'shots/6E-6.png', fullPage: true });

  // Reactivate UITEST DEPOT
  await page.goto('/categories/branches');
  await page.waitForTimeout(500);
  page.once('dialog', (d) => d.accept());
  await page.locator('table tbody tr', { hasText: 'UITEST DEPOT' }).first().locator('button[title*="Activate" i], button:has-text("Activate")').first().click();
  await page.waitForTimeout(700);
  console.log('STEP 6:', { confirmMsg, drvInactiveInUI: /inactive/i.test(drvRowText) });

  // 7. Export on Branch Category & Ride Category tabs
  const [dlBr] = await Promise.all([
    page.waitForEvent('download'),
    page.getByRole('button', { name: /export/i }).click(),
  ]);
  const brCsvLines = fs.readFileSync(await dlBr.path(), 'utf8').trim().split(/\r?\n/);

  await page.goto('/categories/rides');
  await page.waitForTimeout(500);
  const [dlCat] = await Promise.all([
    page.waitForEvent('download'),
    page.getByRole('button', { name: /export/i }).click(),
  ]);
  const catCsvLines = fs.readFileSync(await dlCat.path(), 'utf8').trim().split(/\r?\n/);
  await page.screenshot({ path: 'shots/6E-7.png', fullPage: true });
  console.log('STEP 7:', { brFile: dlBr.suggestedFilename(), brRows: brCsvLines.length - 1, catFile: dlCat.suggestedFilename(), catRows: catCsvLines.length - 1 });
  console.log('SUMMARY:', { consoleErrors, pageErrors, apiErrors });
});
