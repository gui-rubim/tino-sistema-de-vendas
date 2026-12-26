import { defineConfig, devices } from '@playwright/test'

export default defineConfig({
  testDir: 'e2e',
  forbidOnly: !!process.env.CI,
  reporter: 'list',
  use: { baseURL: process.env.ENDERECO ?? 'http://127.0.0.1:8090', trace: 'retain-on-failure' },
  projects: [
    { name: 'computador', use: devices['Desktop Chrome'] },
    { name: 'celular', use: devices['Pixel 7'] },
  ],
})
