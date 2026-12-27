import { defineConfig, devices } from '@playwright/test'

export default defineConfig({
  testDir: 'e2e',
  forbidOnly: !!process.env.CI,
  reporter: 'list',
  use: { baseURL: process.env.ENDERECO ?? 'http://127.0.0.1:8090', trace: 'retain-on-failure' },
  projects: [
    // Primeiro confere que a IA está desligada. Se não estiver, nada mais roda.
    { name: 'sem IA', testMatch: 'sem-ia.setup.ts' },
    { name: 'computador', use: devices['Desktop Chrome'], dependencies: ['sem IA'] },
    { name: 'celular', use: devices['Pixel 7'], dependencies: ['sem IA'] },
  ],
})
