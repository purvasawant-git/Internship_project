const { test, expect } = require('@playwright/test');

test('6A: Login and Header', async ({ page }) => {
  const consoleErrors = [];
  const pageErrors = [];
  const apiErrors = [];

  page.on('console', (msg) => {
    if (msg.type() === 'error' || msg.type() === 'warning') {
      consoleErrors.push(`[${msg.type()}] ${msg.text()}`);
    }
  });
  page.on('pageerror', (err) => pageErrors.push(err.message));
  page.on('response', async (res) => {
    if (res.url().includes('/v1/') && res.status() >= 400) {
      let body = '';
      try { body = (await res.text()).slice(0, 200); } catch {}
      apiErrors.push(`${res.request().method()} ${res.url()} -> ${res.status()} ${body}`);
    }
  });

  // 1. Open /login, submit wrong password
  await page.goto('/login');
  await page.locator('input[type="email"], input[name="email"]').first().fill('admin@autoriders.in');
  await page.locator('input[type="password"]').first().fill('WrongPass123');
  await page.getByRole('button', { name: /sign in/i }).click();
  await page.waitForTimeout(1000);
  const url1 = page.url();
  const body1 = await page.locator('body').innerText();
  await page.screenshot({ path: 'shots/6A-1.png', fullPage: true });
  console.log('STEP 1:', { url: url1, hasError: /invalid|incorrect|failed|error|unauthorized/i.test(body1), apiErrors: [...apiErrors] });
  expect(url1).toContain('/login');

  // Clear tracked errors for step 2+
  apiErrors.length = 0;

  // 2. Log in correctly
  await page.locator('input[type="password"]').first().fill('Admin@2026');
  await page.getByRole('button', { name: /sign in/i }).click();
  await page.waitForURL((u) => !u.pathname.includes('/login'), { timeout: 10000 });
  await page.waitForTimeout(800);
  const headerText = await page.locator('header').innerText();
  await page.screenshot({ path: 'shots/6A-2.png', fullPage: true });
  console.log('STEP 2:', { url: page.url(), hasEmail: headerText.includes('admin@autoriders.in'), hasSuperAdmin: /super admin/i.test(headerText), apiErrors: [...apiErrors] });
  expect(headerText).toContain('admin@autoriders.in');

  // 3. Open app switcher (grid icon) -> 6 apps listed -> click Master -> /drivers
  const switcherBtn = page.getByRole('button', { name: /apps navigation/i });
  await switcherBtn.hover();
  await page.waitForTimeout(400);
  const masterItem = page.getByText('Master', { exact: true }).first();
  if (!(await masterItem.isVisible())) {
    await switcherBtn.click();
    await page.waitForTimeout(400);
  }
  const appNames = ['Dashboard', 'Operations', 'Live', 'Chauffeur', 'Payroll', 'Master'];
  const appsVisible = {};
  for (const a of appNames) {
    appsVisible[a] = await page.getByText(a, { exact: false }).first().isVisible();
  }
  await masterItem.click();
  await page.waitForURL('**/drivers**', { timeout: 10000 });
  await page.waitForTimeout(600);
  const masterBtnClass = await page.locator('header button:has-text("Master")').first().getAttribute('class').catch(() => '');
  await page.screenshot({ path: 'shots/6A-3.png', fullPage: true });
  console.log('STEP 3:', { url: page.url(), appsVisible, masterBtnClass, apiErrors: [...apiErrors] });
  expect(page.url()).toContain('/drivers');

  // 4. Sub-tabs Driver, Admins, Ride Category, Branch Category visible and load
  const tabs = ['Driver', 'Admins', 'Ride Category', 'Branch Category'];
  const tabResults = {};
  for (const t of tabs) {
    const el = page.getByRole('link', { name: t }).or(page.getByRole('button', { name: t })).first();
    tabResults[t] = await el.isVisible();
    if (tabResults[t]) {
      await el.click();
      await page.waitForTimeout(500);
    }
  }
  await page.goto('/drivers');
  await page.waitForTimeout(600);
  await page.screenshot({ path: 'shots/6A-4.png', fullPage: true });
  console.log('STEP 4:', { tabResults, consoleErrors: [...consoleErrors], pageErrors: [...pageErrors], apiErrors: [...apiErrors] });

  // 5. Reload on /drivers (F5)
  await page.reload({ waitUntil: 'networkidle' });
  await page.waitForTimeout(600);
  await page.screenshot({ path: 'shots/6A-5.png', fullPage: true });
  console.log('STEP 5:', { url: page.url(), stillLoggedIn: !page.url().includes('/login'), consoleErrors, pageErrors, apiErrors });
  expect(page.url()).toContain('/drivers');
});
