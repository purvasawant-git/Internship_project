const { test, expect } = require('@playwright/test');
const fs = require('fs');

test('6C follow-up: Real Edit, 6B-7b View Modal, Unfiltered Export', async ({ page }) => {
  await page.goto('/login');
  await page.locator('input').nth(0).fill('admin@autoriders.in');
  await page.locator('input').nth(1).fill('Admin@2026');
  await page.getByRole('button', { name: /sign in/i }).click();
  await page.waitForURL((u) => !u.pathname.includes('/login'), { timeout: 10000 });

  const drvLoad = page.waitForResponse((r) => r.url().includes('/v1/admin/drivers') && r.status() === 200);
  await page.goto('/drivers');
  await drvLoad;
  await page.waitForTimeout(400);

  // 2. 6B Step 7: Open Amit Sharma (first row) in View mode, dump full visible text & screenshot 6B-7b.png
  await page.locator('table tbody tr').first().click();
  await page.waitForTimeout(700);
  const viewModal = page.locator('.fixed.inset-0 > div').last();
  const amitText = await viewModal.innerText();
  await page.screenshot({ path: 'shots/6B-7b.png', fullPage: true });
  console.log('6B-7b MODAL TEXT:\n' + amitText);
  await page.keyboard.press('Escape');
  await page.waitForTimeout(300);

  // 1. Real Edit (NO interception) on UITEST DRIVER ONE EDITED
  const searchIn = page.locator('input[placeholder*="Search" i]').first();
  await searchIn.fill('UITEST');
  await searchIn.press('Enter');
  await page.waitForTimeout(500);
  await page.locator('table tbody tr').first().click();
  await page.waitForTimeout(500);

  const profModal = page.locator('.fixed.inset-0 > div').last();
  await profModal.locator('button:has-text("Edit")').first().click();
  await page.waitForTimeout(300);

  await profModal.locator('input').nth(0).fill('uitest driver one edited');
  // Select STR- UITEST CLIENT category so branch_id == category.branch_id
  const catSel = profModal.locator('select').filter({ has: page.locator('option', { hasText: /STR- UITEST CLIENT/i }) }).first();
  if (await catSel.count()) {
    await catSel.selectOption({ label: 'STR- UITEST CLIENT' }).catch(async () => {
      const val = await catSel.locator('option', { hasText: /STR- UITEST CLIENT/i }).first().getAttribute('value');
      if (val) await catSel.selectOption(val);
    });
  }
  await profModal.locator('input[placeholder*="MH-01" i]').first().fill('MH01UI2026');
  const dateInputs = profModal.locator('input[type="date"]');
  await dateInputs.nth(0).fill('2031-12-31'); // DL Expiry Date
  await dateInputs.nth(1).fill('1990-05-15'); // Date of Birth

  await profModal.getByRole('button', { name: /save changes/i }).click();
  await page.waitForTimeout(800);
  const bodyToast = await page.locator('body').innerText();
  const afterEditText = await profModal.innerText();
  await page.screenshot({ path: 'shots/6C-4b.png', fullPage: true });
  console.log('6C.4 REAL EDIT:', {
    toastShown: /updated|saved/i.test(bodyToast),
    hasNameUpper: afterEditText.includes('UITEST DRIVER ONE EDITED'),
    hasDL: afterEditText.includes('MH01UI2026'),
    hasExpiry: afterEditText.includes('2031-12-31'),
    hasDOB: afterEditText.includes('1990-05-15'),
  });
  expect(afterEditText.includes('UITEST DRIVER ONE EDITED')).toBeTruthy();
  expect(afterEditText.includes('MH01UI2026')).toBeTruthy();
  expect(afterEditText.includes('2031-12-31')).toBeTruthy();
  expect(afterEditText.includes('1990-05-15')).toBeTruthy();

  await page.keyboard.press('Escape');
  await page.waitForTimeout(300);

  // 4. 6C.8 Unfiltered Export
  await searchIn.fill('');
  await searchIn.press('Enter');
  await page.waitForTimeout(500);
  const [download] = await Promise.all([
    page.waitForEvent('download'),
    page.getByRole('button', { name: /export/i }).click(),
  ]);
  const dlPath = await download.path();
  const csvLines = fs.readFileSync(dlPath, 'utf8').trim().split(/\r?\n/);
  console.log('6C.8 UNFILTERED EXPORT:', { filename: download.suggestedFilename(), totalRows: csvLines.length - 1 });
});
