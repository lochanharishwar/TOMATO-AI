import { chromium } from '@playwright/test'
import { mkdir } from 'node:fs/promises'

const origin = process.env.TOMATO_TEST_URL
  || 'http://127.0.0.1:5173'

const password = process.env.TOMATO_TEST_ADMIN_PASSWORD

if (!password) {
  throw new Error('Missing temporary test password')
}

const browser = await chromium.launch({
  channel: 'msedge',
  headless: true,
})

const context = await browser.newContext({
  viewport: {
    width: 1440,
    height: 1000,
  },
})

const page = await context.newPage()

page.setDefaultTimeout(20000)

const runtimeErrors = []
const apiErrors = []

let monitor = false

page.on('pageerror', error => {
  runtimeErrors.push(error.message)
})

page.on('response', response => {

  if (!monitor) return

  const path = new URL(response.url()).pathname

  if (
    response.status() >= 400
    && (
      path.startsWith('/api/')
      || path.startsWith('/v1/')
      || path === '/ready'
      || path === '/openapi.json'
    )
  ) {
    apiErrors.push(`${response.status()} ${path}`)
  }
})

const sections = [
  {
    title: 'Overview',
    route: '/',
    heading: /overview/i,
  },
  {
    title: 'Gateway & Teams',
    route: '/gateway',
    heading: /gateway.*teams/i,
    endpoint: '/api/admin/gateway',
  },
  {
    title: 'Prompts & Evals',
    route: '/prompts',
    heading: /prompts.*evals/i,
    endpoint: '/api/admin/gateway',
  },
  {
    title: 'Traces',
    route: '/traces',
    heading: /traces/i,
  },
  {
    title: 'Refund Agent',
    route: '/agent',
    heading: /refund agent/i,
    endpoint: '/api/agent/orders',
  },
  {
    title: 'API Playground',
    route: '/playground',
    heading: /playground/i,
  },
  {
    title: 'Documentation',
    route: '/documentation',
    heading: /documentation/i,
    endpoint: '/openapi.json',
  },
]

try {

  console.log('\n[LOGIN VERIFICATION]')

  console.log('Checking password-free demo pages...')

  for (const section of sections) {
    await page.goto(origin + section.route)
    await page.getByRole('heading', {
      name: section.heading,
    }).first().waitFor()

    await page.locator('.demo-notice').waitFor()

    console.log(`[PASS] Demo: ${section.title}`)
  }

  await page.goto(origin)

  await page.getByRole('button', {
    name: 'Access live workspace',
    exact: true,
  }).click()

  const passwordField = page.locator(
    'input[type="password"]'
  ).first()

  await passwordField.waitFor()

  await passwordField.fill(password)

  const loginResponse = page.waitForResponse(response =>
    new URL(response.url()).pathname === '/api/auth/login'
  )

  const loginButton = page.getByRole('button', {
    name: /sign in|log in|login|continue/i,
  }).first()

  if (await loginButton.count()) {
    await loginButton.click()
  } else {
    await passwordField.press('Enter')
  }

  const response = await loginResponse

  if (!response.ok()) {
    throw new Error(`Login failed: ${response.status()}`)
  }

  await page.getByText('Gateway & Teams', {
    exact: true,
  }).first().waitFor()

  console.log('[PASS] Administrator login')

  monitor = true

  console.log('\n[SEVEN PAGE VERIFICATION]')

  for (const section of sections) {

    const request = section.endpoint
      ? page.waitForResponse(response =>
          new URL(response.url()).pathname === section.endpoint
        )
      : null

    await page.goto(origin + section.route, {
      waitUntil: 'domcontentloaded',
    })

    await page.getByRole('heading', {
      name: section.heading,
    }).first().waitFor()

    if (request) {
      const result = await request

      if (!result.ok()) {
        throw new Error(
          `${section.title} returned HTTP ${result.status()}`
        )
      }
    }

    await page.waitForTimeout(800)

    const visibleErrors = await page.locator('.gw-error').allTextContents()

    if (visibleErrors.length) {
      throw new Error(
        `${section.title}: ${visibleErrors.join('; ')}`
      )
    }

    console.log(`[PASS] ${section.title}`)
  }

  console.log('\n[INTERACTIVE CONTROLS]')

  await page.goto(origin + '/gateway')

  const search = page.getByPlaceholder('Search teams...')

  await search.waitFor()

  await search.fill('__no_matching_tomato_team__')

  await page.getByText('No teams found.', {
    exact: true,
  }).waitFor()

  await search.clear()

  console.log('[PASS] Team search')

  await page.goto(origin + '/prompts')

  await page.getByRole('button', {
    name: 'Datasets',
    exact: true,
  }).click()

  await page.getByRole('heading', {
    name: /datasets/i,
  }).first().waitFor()

  await page.getByRole('button', {
    name: 'Evaluations',
    exact: true,
  }).click()

  await page.getByRole('heading', {
    name: 'New evaluation',
  }).waitFor()

  console.log('[PASS] Prompt and evaluation navigation')

  await page.goto(origin + '/agent')

  await page.getByRole('button', {
    name: 'Refund records',
    exact: true,
  }).click()

  await page.getByRole('heading', {
    name: 'Mock refund records',
  }).waitFor()

  await page.getByRole('button', {
    name: 'Run agent',
    exact: true,
  }).click()

  await page.getByRole('heading', {
    name: 'Conversation',
  }).waitFor()

  console.log('[PASS] Refund Agent navigation')

  await page.goto(origin + '/documentation')

  await page.getByRole('button', {
    name: 'API reference',
    exact: true,
  }).click()

  const endpointSearch = page.getByPlaceholder(
    'Search endpoints...'
  )

  await endpointSearch.waitFor()

  await endpointSearch.fill('/v1/chat/completions')

  await page.locator('.doc-endpoint').filter({
    hasText: '/v1/chat/completions',
  }).first().waitFor()

  console.log('[PASS] Live API reference search')

  await page.waitForTimeout(500)

  if (runtimeErrors.length) {
    throw new Error(
      `JavaScript errors: ${runtimeErrors.join('; ')}`
    )
  }

  if (apiErrors.length) {
    throw new Error(
      `API errors: ${apiErrors.join('; ')}`
    )
  }

  console.log('\nJavaScript errors: 0')
  console.log('Failed monitored API requests: 0')
  console.log('ALL BROWSER SMOKE TESTS PASSED')

} catch (error) {

  await mkdir('test-artifacts', {
    recursive: true,
  })

  await page.screenshot({
    path: 'test-artifacts/ui-failure.png',
    fullPage: true,
  }).catch(() => {})

  console.error('\nBROWSER TEST FAILED:', error.message)

  console.error(
    'Screenshot: frontend/test-artifacts/ui-failure.png'
  )

  process.exitCode = 1

} finally {
  await browser.close()
}