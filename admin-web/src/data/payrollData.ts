// ── Steady Chauffeurs (Designation: "Driver" for everyone) ────────────────
export interface DriverPayrollProfile {
  empCode: string
  name: string
  designation: 'Driver'
  branch: string
  category: string
  state: 'Maharashtra' | 'Gujarat' | 'Karnataka'
  gender: 'Male' | 'Female'
  doj: string
  pan: string
  pfNo: string
  esicNo: string
  uan: string
  bankName: string
  bankAccount: string
  basic: number
  hra: number
  convenience: number
  otherAllowance: number
  totalPackage: number
}

export const PAYROLL_BRANCHES = [
  'All Branches',
  'Mumbai Central',
  'Pune Hinjewadi',
  'Delhi Aerocity',
  'Bengaluru Whitefield',
  'Hyderabad Hitech City',
]

export const PAYROLL_CATEGORIES = [
  'All Categories',
  'Mumbai Central - STR',
  'Mumbai Central - Corporate',
  'Pune Hinjewadi - STR',
  'Delhi Aerocity - STR',
  'Bengaluru Whitefield - STR',
  'Hyderabad Hitech City - STR',
]

export const STEADY_DRIVERS: DriverPayrollProfile[] = [
  {
    empCode: 'DRV-101',
    name: 'Dinesh Sharma',
    designation: 'Driver',
    branch: 'Mumbai Central',
    category: 'Mumbai Central - STR',
    state: 'Maharashtra',
    gender: 'Male',
    doj: '15/06/2024',
    pan: 'ABCDE1234F',
    pfNo: 'MH/BOM/10045/101',
    esicNo: '3100100101',
    uan: '100987654101',
    bankName: 'HDFC Bank',
    bankAccount: '50100451234101',
    basic: 12500,
    hra: 3000,
    convenience: 1600,
    otherAllowance: 6400,
    totalPackage: 23500,
  },
  {
    empCode: 'DRV-102',
    name: 'Sunil Verma',
    designation: 'Driver',
    branch: 'Pune Hinjewadi',
    category: 'Pune Hinjewadi - STR',
    state: 'Maharashtra',
    gender: 'Male',
    doj: '10/08/2024',
    pan: 'BCDEF2345G',
    pfNo: 'MH/PUN/10045/102',
    esicNo: '3100100102',
    uan: '100987654102',
    bankName: 'ICICI Bank',
    bankAccount: '00040151234102',
    basic: 11800,
    hra: 2600,
    convenience: 1600,
    otherAllowance: 5500,
    totalPackage: 21500,
  },
  {
    empCode: 'DRV-103',
    name: 'Amit Sharma',
    designation: 'Driver',
    branch: 'Mumbai Central',
    category: 'Mumbai Central - Corporate',
    state: 'Maharashtra',
    gender: 'Male',
    doj: '01/03/2024',
    pan: 'CDEFG3456H',
    pfNo: 'MH/BOM/10045/103',
    esicNo: '3100100103',
    uan: '100987654103',
    bankName: 'State Bank of India',
    bankAccount: '309876543103',
    basic: 13000,
    hra: 3200,
    convenience: 1800,
    otherAllowance: 7000,
    totalPackage: 25000,
  },
  {
    empCode: 'DRV-104',
    name: 'Rajesh Kumar',
    designation: 'Driver',
    branch: 'Delhi Aerocity',
    category: 'Delhi Aerocity - STR',
    state: 'Maharashtra',
    gender: 'Male',
    doj: '20/11/2024',
    pan: 'DEFGH4567J',
    pfNo: 'DL/DEL/10045/104',
    esicNo: '3100100104',
    uan: '100987654104',
    bankName: 'Axis Bank',
    bankAccount: '91801005432104',
    basic: 12000,
    hra: 2800,
    convenience: 1600,
    otherAllowance: 5600,
    totalPackage: 22000,
  },
  {
    empCode: 'DRV-105',
    name: 'Vikram Singh',
    designation: 'Driver',
    branch: 'Bengaluru Whitefield',
    category: 'Bengaluru Whitefield - STR',
    state: 'Karnataka',
    gender: 'Male',
    doj: '05/01/2024',
    pan: 'EFGHI5678K',
    pfNo: 'KA/BLR/10045/105',
    esicNo: '3100100105',
    uan: '100987654105',
    bankName: 'Kotak Mahindra Bank',
    bankAccount: '441122334105',
    basic: 13500,
    hra: 3500,
    convenience: 1800,
    otherAllowance: 7200,
    totalPackage: 26000,
  },
  {
    empCode: 'DRV-106',
    name: 'Suresh Patil',
    designation: 'Driver',
    branch: 'Pune Hinjewadi',
    category: 'Pune Hinjewadi - STR',
    state: 'Maharashtra',
    gender: 'Male',
    doj: '12/02/2025',
    pan: 'FGHIJ6789L',
    pfNo: 'MH/PUN/10045/106',
    esicNo: '3100100106',
    uan: '100987654106',
    bankName: 'HDFC Bank',
    bankAccount: '50100451234106',
    basic: 11000,
    hra: 2200,
    convenience: 1500,
    otherAllowance: 4800,
    totalPackage: 19500,
  },
  {
    empCode: 'DRV-107',
    name: 'Manoj Pawar',
    designation: 'Driver',
    branch: 'Hyderabad Hitech City',
    category: 'Hyderabad Hitech City - STR',
    state: 'Karnataka',
    gender: 'Male',
    doj: '18/05/2025',
    pan: 'GHIJK7890M',
    pfNo: 'TS/HYD/10045/107',
    esicNo: '3100100107',
    uan: '100987654107',
    bankName: 'ICICI Bank',
    bankAccount: '00040151234107',
    basic: 11500,
    hra: 2500,
    convenience: 1500,
    otherAllowance: 5000,
    totalPackage: 20500,
  },
  {
    empCode: 'DRV-108',
    name: 'Deepak Joshi',
    designation: 'Driver',
    branch: 'Delhi Aerocity',
    category: 'Delhi Aerocity - STR',
    state: 'Gujarat',
    gender: 'Male',
    doj: '04/04/2024',
    pan: 'HIJKL8901N',
    pfNo: 'DL/DEL/10045/108',
    esicNo: '3100100108',
    uan: '100987654108',
    bankName: 'Bank of Baroda',
    bankAccount: '29810100012108',
    basic: 12200,
    hra: 2700,
    convenience: 1600,
    otherAllowance: 5500,
    totalPackage: 22000,
  },
]

export const OVERTIME_HOURS_BY_EMP: Record<string, { hours: number; rate: number }> = {
  'DRV-101': { hours: 18, rate: 135 },
  'DRV-102': { hours: 14, rate: 160 },
  'DRV-103': { hours: 22, rate: 120 },
  'DRV-104': { hours: 10, rate: 145 },
  'DRV-105': { hours: 20, rate: 135 },
  'DRV-106': { hours: 8, rate: 160 },
  'DRV-107': { hours: 12, rate: 120 },
  'DRV-108': { hours: 16, rate: 145 },
}

export const INITIAL_PAYROLL_LOANS = [
  {
    id: 'LN-2026-001',
    empCode: 'DRV-101',
    name: 'Dinesh Sharma',
    principal: 25000,
    interestRate: 6,
    installments: 10,
    monthlyEMI: 2650,
    repaid: 7950,
    balance: 18550,
    granter1: 'Amit Sharma (DRV-103)',
    granter2: 'Sunil Verma (DRV-102)',
    status: 'Active' as const,
  },
  {
    id: 'LN-2026-002',
    empCode: 'DRV-102',
    name: 'Sunil Verma',
    principal: 18000,
    interestRate: 5,
    installments: 9,
    monthlyEMI: 2083,
    repaid: 6249,
    balance: 12498,
    granter1: 'Suresh Patil (DRV-106)',
    granter2: 'Dinesh Sharma (DRV-101)',
    status: 'Active' as const,
  },
  {
    id: 'LN-2026-003',
    empCode: 'DRV-105',
    name: 'Vikram Singh',
    principal: 30000,
    interestRate: 6,
    installments: 12,
    monthlyEMI: 2650,
    repaid: 31800,
    balance: 0,
    granter1: 'Manoj Pawar (DRV-107)',
    granter2: 'Rajesh Kumar (DRV-104)',
    status: 'Closed' as const,
  },
]

export const INITIAL_LOAN_SCHEDULES: Record<
  string,
  Array<{
    installmentNo: number
    date: string
    principalDeducted: number
    interestDeducted: number
    totalDeduction: number
    balanceRemaining: number
  }>
> = {
  'DRV-101': [
    { installmentNo: 1, date: '01 Oct 2026', principalDeducted: 2500, interestDeducted: 150, totalDeduction: 2650, balanceRemaining: 23850 },
    { installmentNo: 2, date: '01 Nov 2026', principalDeducted: 2500, interestDeducted: 150, totalDeduction: 2650, balanceRemaining: 21200 },
    { installmentNo: 3, date: '01 Dec 2026', principalDeducted: 2500, interestDeducted: 150, totalDeduction: 2650, balanceRemaining: 18550 },
  ],
  'DRV-102': [
    { installmentNo: 1, date: '01 Oct 2026', principalDeducted: 2000, interestDeducted: 83, totalDeduction: 2083, balanceRemaining: 16664 },
    { installmentNo: 2, date: '01 Nov 2026', principalDeducted: 2000, interestDeducted: 83, totalDeduction: 2083, balanceRemaining: 14581 },
    { installmentNo: 3, date: '01 Dec 2026', principalDeducted: 2000, interestDeducted: 83, totalDeduction: 2083, balanceRemaining: 12498 },
  ],
}

export const INITIAL_REIMBURSEMENTS = [
  {
    id: 'rb-1',
    empCode: 'DRV-101',
    name: 'Dinesh Sharma',
    branch: 'Mumbai Central',
    category: 'Mumbai Central - STR',
    claimId: 'CLM-2026-101',
    expenseType: 'Toll & Parking',
    billDate: '12 Dec 2026',
    claimedAmount: 850,
    receiptName: 'mumbai_sea_link_toll.pdf',
    payoutIn: "Dec'26",
  },
  {
    id: 'rb-2',
    empCode: 'DRV-103',
    name: 'Amit Sharma',
    branch: 'Mumbai Central',
    category: 'Mumbai Central - Corporate',
    claimId: 'CLM-2026-102',
    expenseType: 'Outstation DA / Night Halt',
    billDate: '14 Dec 2026',
    claimedAmount: 1450,
    receiptName: 'pune_night_halt_slip.jpg',
    payoutIn: "Dec'26",
  },
  {
    id: 'rb-3',
    empCode: 'DRV-104',
    name: 'Rajesh Kumar',
    branch: 'Delhi Aerocity',
    category: 'Delhi Aerocity - STR',
    claimId: 'CLM-2026-103',
    expenseType: 'Fuel / CNG Emergency',
    billDate: '15 Dec 2026',
    claimedAmount: 1200,
    receiptName: 'igl_cng_receipt.pdf',
    payoutIn: "Dec'26",
  },
  {
    id: 'rb-4',
    empCode: 'DRV-105',
    name: 'Vikram Singh',
    branch: 'Bengaluru Whitefield',
    category: 'Bengaluru Whitefield - STR',
    claimId: 'CLM-2026-104',
    expenseType: 'Border Tax / Entry Permit',
    billDate: '16 Dec 2026',
    claimedAmount: 650,
    receiptName: 'hosur_border_permit.pdf',
    payoutIn: "Dec'26",
  },
]

export const INITIAL_ARREARS = [
  {
    id: 'arr-1',
    empCode: 'DRV-101',
    name: 'Dinesh Sharma',
    designation: 'Driver' as const,
    period: "Oct'26",
    basicDiff: 1200,
    hraDiff: 240,
    convDiff: 200,
    otherAllowanceDiff: 360,
    grandTotal: 2000,
    status: 'Calculated' as const,
  },
  {
    id: 'arr-2',
    empCode: 'DRV-103',
    name: 'Amit Sharma',
    designation: 'Driver' as const,
    period: "Nov'26",
    basicDiff: 1500,
    hraDiff: 300,
    convDiff: 200,
    otherAllowanceDiff: 500,
    grandTotal: 2500,
    status: 'Disbursed' as const,
  },
  {
    id: 'arr-3',
    empCode: 'DRV-106',
    name: 'Suresh Patil',
    designation: 'Driver' as const,
    period: "Nov'26",
    basicDiff: 800,
    hraDiff: 200,
    convDiff: 100,
    otherAllowanceDiff: 200,
    grandTotal: 1300,
    status: 'Pending' as const,
  },
]

export const INITIAL_STOP_SALARY = [
  {
    id: 'hold-1',
    empCode: 'DRV-106',
    name: 'Suresh Patil',
    branch: 'Pune Hinjewadi',
    reason: 'Pending vehicle handover & fuel log verification',
    effectiveMonth: 'December',
    effectiveYear: 2026,
    addedOn: '15 Dec 2026',
  },
]

export const INITIAL_SETTLEMENTS = [
  {
    id: 'ff-1',
    empCode: 'DRV-108',
    name: 'Deepak Joshi',
    designation: 'Driver' as const,
    leavingDate: '30 Nov 2026',
    settlementDate: '05 Dec 2026',
    earnedSalary: 22000,
    gratuity: 14077,
    leaveEncashment: 7333,
    deductions: 1500,
    netPay: 41910,
    processedOn: '02 Dec 2026',
    isLocked: false,
    status: 'Ready for Delivery' as const,
  },
]

export const INITIAL_LEAVE_TRACKER = STEADY_DRIVERS.map((d, idx) => {
  const fullDays = [2, 3, 1, 2, 0, 4, 1, 2][idx % 8]
  const halfDays = [1, 0, 2, 1, 0, 1, 2, 0][idx % 8]
  const availedThisYear = fullDays + halfDays * 0.5
  const storedLifetime = Math.min(45, (idx + 6) * 2.5)
  const currentBalance = Math.max(0, Math.round((storedLifetime - availedThisYear) * 10) / 10)
  return {
    empCode: d.empCode,
    name: d.name,
    designation: 'Driver' as const,
    monthlyAccrual: 2.5,
    fullDays,
    halfDays,
    storedLifetime,
    availedThisYear,
    currentBalance,
    status: storedLifetime >= 45 ? ('Capped at 45 Days' as const) : ('Accruing' as const),
  }
})

// ── Professional Tax Calculator Function (Statutory Rules) ───────────────────
export function calculatePT(grossPay: number, state: string, gender: string = 'Male'): number {
  if (state === 'Maharashtra') {
    if (gender === 'Female' && grossPay < 25000) return 0
    if (grossPay < 7500) return 0
    if (grossPay <= 10000) return 175
    return 200 // Standard (February is 300)
  }
  if (state === 'Gujarat') {
    if (grossPay <= 5999) return 0
    if (grossPay <= 8999) return 80
    if (grossPay <= 11999) return 150
    return 200
  }
  if (state === 'Karnataka') {
    if (grossPay < 15000) return 0
    return 200
  }
  return 200
}
