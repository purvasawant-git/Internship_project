const { test, expect } = require('@playwright/test');

test('6B follow-up: Modal text, filter page resets, Refresh spinner', async ({ page }) => {
  await page.goto('/login');
  await page.locator('input[type="email"], input[name="email"]').first().fill('admin@autoriders.in');
  await page.locator('input[type="password"]').first().fill('Admin@2026');
  await page.getByRole('button', { name: /sign in/i }).click();
  await page.waitForURL((u) => !u.pathname.includes('/login'), { timeout: 10000 });

  const drvLoad = page.waitForResponse((r) => r.url().includes('/v1/admin/drivers') && r.status() === 200);
  await page.goto('/drivers');
  await drvLoad;
  await page.waitForTimeout(400);

  // Step 5: Active count + page reset to 1 on filter changes
  const activeText = await page.locator('body').innerText();
  const activeCountMatch = activeText.match(/(\d+)\s+total\s+drivers/i);
  // Go to page 2 first
  await page.getByRole('button', { name: /next/i }).click();
  await page.waitForTimeout(400);
  const p2Text = await page.locator('body').innerText();
  const wasPage2 = /Page 2 of/i.test(p2Text);

  const statusSelect = page.locator('select').filter({ has: page.locator('option', { hasText: /Inactive/i }) }).first();
  await statusSelect.selectOption({ label: 'Inactive Drivers' }).catch(() => statusSelect.selectOption('inactive'));
  await page.waitForTimeout(400);
  const afterInactivePage1 = /Page 1 of/i.test(await page.locator('body').innerText());

  await statusSelect.selectOption({ label: 'Active Drivers' }).catch(() => statusSelect.selectOption('active'));
  await page.waitForTimeout(400);
  await page.getByRole('button', { name: /next/i }).click();
  await page.waitForTimeout(400);
  const branchSelect = page.locator('select').filter({ has: page.locator('option', { hasText: /Mumbai Central/i }) }).first();
  const mcOpt = await branchSelect.locator('option', { hasText: /Mumbai Central/i }).first().getAttribute('value');
  await branchSelect.selectOption(mcOpt);
  await page.waitForTimeout(400);
  const afterBranchPage1 = /Page 1 of/i.test(await page.locator('body').innerText());
  const firstOpt = await branchSelect.locator('option').first().getAttribute('value');
  await branchSelect.selectOption(firstOpt);
  await page.waitForTimeout(400);

  console.log('STEP 5 FOLLOWUP:', {
    activeTotal: activeCountMatch ? activeCountMatch[1] : null,
    wasPage2,
    afterInactivePage1,
    afterBranchPage1,
  });

  // Step 7: Open first row in View mode, dump full modal text + screenshot 6B-7b.png
  await page.locator('table tbody tr').first().click();
  await page.waitForTimeout(800);
  // Modal container is the fixed overlay's inner card
  const modalCard = page.locator('.fixed.inset-0 > div').last();
  const modalText = await modalCard.innerText();
  await page.screenshot({ path: 'shots/6B-7b.png', fullPage: true });
  console.log('MODAL FULL TEXT:\n' + modalText);
  await page.keyboard.press('Escape');
  await page.waitForTimeout(300);

  // Step 8: Refresh spinner check (intercept briefly or check animate-spin class immediately on click)
  const refreshBtn = page.getByRole('button', { name: /refresh/i });
  await page.route('**/v1/admin/drivers**', async (route) => {
    await new Promise((r) => setTimeout(r, 300));
    await route.continue();
  });
  await refreshBtn.click();
  await page.waitForTimeout(80);
  const spinnerVisible = await page.locator('.animate-spin').first().isVisible().catch(() => false);
  await page.waitForTimeout(500);
  console.log('STEP 8 SPINNER:', { spinnerVisible });
});
