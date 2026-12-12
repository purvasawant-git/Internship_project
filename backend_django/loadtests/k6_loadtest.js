import http from 'k6/http';
import { check, sleep } from 'k6';

export const options = {
  scenarios: {
    admin_traffic: {
      executor: 'constant-arrival-rate',
      rate: 1000,
      timeUnit: '1s',
      duration: '1m',
      preAllocatedVUs: 100,
      maxVUs: 500,
      exec: 'adminScenario',
    },
    driver_traffic: {
      executor: 'constant-arrival-rate',
      rate: 300,
      timeUnit: '1s',
      duration: '1m',
      preAllocatedVUs: 50,
      maxVUs: 200,
      exec: 'driverScenario',
    },
  },
  thresholds: {
    http_req_failed: ['rate<0.001'],
    http_req_duration: ['p(95)<200'],
  },
};

const BASE_URL = __ENV.BASE_URL || 'http://127.0.0.1:8000';
const ADMIN_TOKEN = __ENV.ADMIN_TOKEN || '';
const DRIVER_TOKEN = __ENV.DRIVER_TOKEN || '';

export function adminScenario() {
  const headers = { Authorization: `Bearer ${ADMIN_TOKEN}` };
  const res = http.get(`${BASE_URL}/v1/admin/attendance?month=2026-12&page=1&limit=25`, { headers });
  check(res, { 'admin status 200': (r) => r.status === 200 });
}

export function driverScenario() {
  const headers = { Authorization: `Bearer ${DRIVER_TOKEN}` };
  const res = http.get(`${BASE_URL}/v1/attendance/today`, { headers });
  check(res, { 'driver status 200': (r) => r.status === 200 });
}
