const { test, expect } = require('@playwright/test');
const fs = require('fs');

test('6D & 6E follow-up', async ({ page }) => {
  await page.goto('/login');
  await page.locator('input').nth(0).fill('admin@autoriders.in');
  await page.locator('input').nth(1).fill('Admin@2026');
  await page.getByRole('button', { name: /sign in/i }).click();
  await page.waitForURL((u) => !u.pathname.includes('/login'), { timeout: 10000 });

  // A. 6E.4: First reactivate STR- UITEST CLIENT TWO & UITEST CORP CAT if inactive, or view All
  const catRes = page.waitForResponse((r) => r.url().includes('/v1/admin/categories') && r.status() === 200);
  await page.goto('/categories/rides');
  await catRes;
  await page.waitForTimeout(400);

  // Switch status filter to All so UITEST categories are visible
  const statusSel = page.locator('select').filter({ has: page.locator('option', { hasText: /Inactive/i }) }).first();
  if (await statusSel.count()) {
    await statusSel.selectOption('all', { timeout: 2000 }).catch(async () => {
      const opt = await statusSel.locator('option', { hasText: /All/i }).first().getAttribute('value');
      if (opt !== null) await statusSel.selectOption(opt);
    });
    await page.waitForTimeout(300);
  }

  // B. Screenshot Corporate row showing "—"
  const corpRow = page.locator('table tbody tr', { hasText: 'UITEST CORP CAT' }).first();
  const corpRowText = await corpRow.innerText();
  await page.screenshot({ path: 'shots/6E-2b.png', fullPage: true });
  console.log('B CORP ROW:', corpRowText.replace(/\n+/g, ' | '));

  // A. Edit STR- UITEST CLIENT TWO: 22:00 + 10h -> 08:00, then 14h -> 12:00, then 9.5h -> 07:30
  for (const [hrs, expectedTo] of [['10', '08:00'], ['14', '12:00'], ['9.5', '07:30']]) {
    const strRow = page.locator('table tbody tr', { hasText: 'STR- UITEST CLIENT TWO' }).first();
    await strRow.locator('button[title*="Edit" i], button:has-text("Edit")').first().click();
    await page.waitForTimeout(300);
    const editModal = page.locator('.fixed.inset-0 > div').last();
    await editModal.locator('input[placeholder*="9.5 or 24" i]').first().fill(hrs);
    await editModal.getByRole('button', { name: /save|update/i }).last().click();
    await page.waitForTimeout(600);
    const rowText = await page.locator('table tbody tr', { hasText: 'STR- UITEST CLIENT TWO' }).first().innerText();
    console.log(`A EDIT ${hrs}h -> expect ${expectedTo}:`, rowText.includes(expectedTo));
    expect(rowText.includes(expectedTo)).toBeTruthy();
  }
  await page.screenshot({ path: 'shots/6E-4b.png', fullPage: true });

  // D. 6E.7 Filtered Export on Ride Category (Active only -> 10 rows)
  if (await statusSel.count()) {
    await statusSel.selectOption('active', { timeout: 2000 }).catch(async () => {
      const opt = await statusSel.locator('option', { hasText: /^Active/i }).first().getAttribute('value');
      if (opt !== null) await statusSel.selectOption(opt);
    });
    await page.waitForTimeout(300);
  }
  const [dlCat] = await Promise.all([
    page.waitForEvent('download'),
    page.getByRole('button', { name: /export/i }).click(),
  ]);
  const catCsv = fs.readFileSync(await dlCat.path(), 'utf8').trim().split(/\r?\n/);
  console.log('D RIDE EXPORT (Active):', { rows: catCsv.length - 1, sampleRow: catCsv[1] });

  // C. 6E.6: Deactivate UITEST DEPOT -> screenshot Ride Category tab showing UITEST DEPOT categories Inactive -> Reactivate
  await page.goto('/categories/branches');
  await page.waitForTimeout(500);
  let confirmText = '';
  page.once('dialog', (d) => { confirmText = d.message(); d.accept(); });
  await page.locator('table tbody tr', { hasText: 'UITEST DEPOT' }).first().locator('button[title*="Deactivate" i], button:has-text("Deactivate")').first().click();
  await page.waitForTimeout(700);
  console.log('C CONFIRM TEXT:', JSON.stringify(confirmText));

  // D. Filtered Export on Branch Category (search "UITEST" -> 2 rows)
  const brSearch = page.locator('input[placeholder*="Search" i]').first();
  await brSearch.fill('UITEST');
  await page.waitForTimeout(300);
  const [dlBr] = await Promise.all([
    page.waitForEvent('download'),
    page.getByRole('button', { name: /export/i }).click(),
  ]);
  const brCsv = fs.readFileSync(await dlBr.path(), 'utf8').trim().split(/\r?\n/);
  console.log('D BRANCH EXPORT (search UITEST):', { rows: brCsv.length - 1, lines: brCsv });

  await page.goto('/categories/rides');
  await page.waitForTimeout(500);
  const statusSel2 = page.locator('select').filter({ has: page.locator('option', { hasText: /All/i }) }).first();
  if (await statusSel2.count()) {
    const opt = await statusSel2.locator('option', { hasText: /All/i }).first().getAttribute('value');
    if (opt !== null) await statusSel2.selectOption(opt);
    await page.waitForTimeout(300);
  }
  await page.screenshot({ path: 'shots/6E-6b.png', fullPage: true });

  // Reactivate UITEST DEPOT
  await page.goto('/categories/branches');
  await page.waitForTimeout(500);
  page.once('dialog', (d) => d.accept());
  await page.locator('table tbody tr', { hasText: 'UITEST DEPOT' }).first().locator('button[title*="Activate" i], button:has-text("Activate")').first().click();
  await page.waitForTimeout(600);
});
