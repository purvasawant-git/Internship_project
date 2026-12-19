const { test, expect } = require('@playwright/test');

test('6D follow-up: Permissions, Filters, Toasts, Transfer Ownership validation', async ({ page }) => {
  await page.goto('/login');
  await page.locator('input').nth(0).fill('admin@autoriders.in');
  await page.locator('input').nth(1).fill('Admin@2026');
  await page.getByRole('button', { name: /sign in/i }).click();
  await page.waitForURL((u) => !u.pathname.includes('/login'), { timeout: 10000 });

  const admLoad = page.waitForResponse((r) => r.url().includes('/v1/admin/admins') && r.status() === 200);
  await page.goto('/admins');
  await admLoad;
  await page.waitForTimeout(500);

  // 2. 6D.1 with 2 admins: search by name, email, status filter, branch filter, role pills
  const pillInfo = await page.locator('table tbody tr td:nth-child(5) span').evaluateAll((els) =>
    els.map((e) => ({ text: e.textContent?.trim(), cls: e.className }))
  );

  const searchIn = page.locator('input[placeholder*="Search" i]').first();
  await searchIn.fill('UITEST');
  await searchIn.press('Enter');
  await page.waitForTimeout(300);
  const byNameCount = await page.locator('table tbody tr').count();

  await searchIn.fill('uitest_ba@autoriders.in');
  await searchIn.press('Enter');
  await page.waitForTimeout(300);
  const byEmailCount = await page.locator('table tbody tr').count();

  await searchIn.fill('');
  await searchIn.press('Enter');
  await page.waitForTimeout(300);

  const statusSel = page.locator('select').filter({ has: page.locator('option', { hasText: /Inactive/i }) }).first();
  await statusSel.selectOption('inactive');
  await page.waitForTimeout(300);
  const inactCount = await page.locator('table tbody tr').count();
  await statusSel.selectOption('all');
  await page.waitForTimeout(300);
  const allCount = await page.locator('table tbody tr').count();
  await statusSel.selectOption('active');
  await page.waitForTimeout(300);

  const brSel = page.locator('select').filter({ has: page.locator('option', { hasText: /Mumbai Central/i }) }).first();
  const mcVal = await brSel.locator('option', { hasText: /Mumbai Central/i }).first().getAttribute('value');
  await brSel.selectOption(mcVal);
  await page.waitForTimeout(300);
  const mcCount = await page.locator('table tbody tr').count();
  const allDepotsVal = await brSel.locator('option').first().getAttribute('value');
  await brSel.selectOption(allDepotsVal);
  await page.waitForTimeout(300);

  await page.screenshot({ path: 'shots/6D-1b.png', fullPage: true });
  console.log('6D.1 FILTERS:', { byNameCount, byEmailCount, inactCount, allCount, mcCount, pillInfo });

  // 1. 6D.4: Open UITEST Branch Admin -> Edit -> permission auto-tick test
  await page.locator('table tbody tr', { hasText: 'uitest_ba@autoriders.in' }).first().click();
  await page.waitForTimeout(500);
  const profModal = page.locator('.fixed.inset-0 > div').last();
  await profModal.locator('button:has-text("Edit")').first().click();
  await page.waitForTimeout(300);

  // Find Driver Registry View / Edit permission checkboxes
  const editCb = profModal.locator(':text("Driver Registry Edit") >> .. >> input[type="checkbox"]').first();
  const viewCb = profModal.locator(':text("Driver Registry View") >> .. >> input[type="checkbox"]').first();
  if (await viewCb.isChecked()) await viewCb.uncheck();
  await page.waitForTimeout(100);
  await editCb.check();
  await page.waitForTimeout(100);
  const viewAutoTicked = await viewCb.isChecked();
  await viewCb.uncheck();
  await page.waitForTimeout(100);
  const editAutoUnticked = !(await editCb.isChecked());
  // Re-tick Edit (auto-ticks View) and Save
  await editCb.check();
  await page.waitForTimeout(100);
  await profModal.getByRole('button', { name: /save/i }).first().click();
  await page.waitForTimeout(700);
  await page.screenshot({ path: 'shots/6D-4b.png', fullPage: true });
  console.log('6D.4 PERMS:', { viewAutoTicked, editAutoUnticked });
  expect(viewAutoTicked).toBe(true);
  expect(editAutoUnticked).toBe(true);

  await page.keyboard.press('Escape');
  await page.waitForTimeout(300);

  // 3. 6D.5: Deactivate & Activate toast capture
  const baRow = page.locator('table tbody tr', { hasText: 'uitest_ba@autoriders.in' }).first();
  page.once('dialog', (d) => d.accept());
  await baRow.locator('button[title*="Deactivate" i], button:has-text("Deactivate")').first().click();
  await page.waitForTimeout(600);
  const deactToast = await page.locator('body').innerText();
  const deactMatch = deactToast.match(/Admin ".*" deactivated successfully!/i);

  await statusSel.selectOption('inactive');
  await page.waitForTimeout(400);
  page.once('dialog', (d) => d.accept());
  await page.locator('table tbody tr', { hasText: 'uitest_ba@autoriders.in' }).first().locator('button[title*="Activate" i], button:has-text("Activate")').first().click();
  await page.waitForTimeout(600);
  const actToast = await page.locator('body').innerText();
  const actMatch = actToast.match(/Admin ".*" activated successfully!/i);
  console.log('6D.5 TOASTS:', { deactToast: deactMatch ? deactMatch[0] : null, actToast: actMatch ? actMatch[0] : null });

  // 4. 6D.7: Transfer Ownership exact validation text for same email
  await page.getByRole('button', { name: /transfer ownership/i }).click();
  await page.waitForTimeout(400);
  const toModal = page.locator('.fixed.inset-0 > div').last();
  await toModal.locator('input[type="email"], input').first().fill('admin@autoriders.in');
  await toModal.getByRole('button', { name: /next|continue|verify|proceed|review/i }).first().click();
  await page.waitForTimeout(400);
  const toText = await toModal.innerText();
  await page.screenshot({ path: 'shots/6D-7b.png', fullPage: true });
  console.log('6D.7 MODAL TEXT:\n' + toText);
  await page.keyboard.press('Escape');
});
