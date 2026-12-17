/**
 * Static demo reference data for the Pegas Bank Voice & Text Support UI.
 * Summarized from:
 *   - pegas_agent/knowledge/docs/*.md (10 public knowledge docs)
 *   - pegas_agent/mocks/store.py (mock customers, OTP, branches)
 *   - pegas_agent/registry.yaml (multi-agent routing & gates)
 */

window.PEGAS_DEMO_DATA = {
  agents: [
    { id: "pegas_orchestrator", label: "Orchestrator", kind: "gate" },
    { id: "language_agent", label: "Language", kind: "gate" },
    { id: "intent_analyzer_agent", label: "Intent", kind: "gate" },
    { id: "knowledge_agent", label: "Knowledge", kind: "public" },
    { id: "mfa_agent", label: "MFA", kind: "gate" },
    { id: "profile_agent", label: "Profile", kind: "restricted" },
    { id: "booking_agent", label: "Booking", kind: "restricted" },
  ],

  scenarios: [
    {
      id: "public-qa",
      title: "Public Banking Q&A (RAG Lookup)",
      tag: "Unrestricted · No MFA",
      tagClass: "tag-public",
      goal: "Show instant answers grounded in the Qdrant knowledge base with no login required.",
      route: [
        { label: "Language", kind: "gate" },
        { label: "Intent", kind: "gate" },
        { label: "Knowledge", kind: "public" },
      ],
      steps: [
        {
          say: "English",
          note: "Clears the mandatory language gate.",
        },
        {
          say: "What is your 5-year fixed mortgage rate, and how much is the monthly fee on Everyday Chequing?",
          note: "Ask any rate, fee, limit, or branch-hours question from the Knowledge Base tab.",
        },
        {
          say: "What are the Interac e-Transfer limits and international ATM fees?",
          note: "Follow-up public question in the same call.",
        },
      ],
      watchFor:
        "Routes straight to knowledge_agent without requesting PII or OTP. Expect 4.49% APR (5-yr fixed), $0 chequing fee with $3,000 minimum balance (otherwise $10.95/mo), $3,000/transfer ($10,000/day), and $5.00 international ATM fee.",
    },
    {
      id: "mfa-profile",
      title: "Account Balances & Profile Lookup (2-Step MFA)",
      tag: "Restricted · 2-Step MFA",
      tagClass: "tag-mfa",
      goal: "Demonstrate automatic 2-step identity verification (PII lookup + 6-digit OTP) protecting private account data.",
      route: [
        { label: "Language", kind: "gate" },
        { label: "Intent", kind: "gate" },
        { label: "MFA", kind: "gate" },
        { label: "Profile", kind: "restricted" },
      ],
      steps: [
        {
          say: "English",
          note: "Select language.",
        },
        {
          say: "Can you check my account balances and membership tier?",
          note: "Triggers restricted profile_information intent and auto-injects MFA.",
        },
        {
          say: "My date of birth is May 12, 1988, phone is 416-555-0100, and postal code is M5V 2T6.",
          note: "Alex Rivard's PII (can also answer 1–2 fields at a time when prompted).",
        },
        {
          say: "SMS",
          note: "Choose SMS or Email for the mock 6-digit verification code.",
        },
        {
          say: "1 2 3 4 5 6",
          note: "Mock OTP code. Once verified, hands off immediately to profile_agent.",
        },
      ],
      watchFor:
        "mfa_agent verifies PII first, asks SMS vs. Email, sends to masked destination (***-***-0100), verifies 123456, then profile_agent reads Alex Rivard's Premier Gold tier and balances ($4,820.50 Chequing, $25,400.00 Savings, -$340.25 Visa).",
    },
    {
      id: "branch-booking",
      title: "Branch Appointment Booking",
      tag: "Restricted · Booking",
      tagClass: "tag-mfa",
      goal: "Book an in-person branch visit — uses the verified customer's profile name automatically without re-asking.",
      route: [
        { label: "Language", kind: "gate" },
        { label: "Intent", kind: "gate" },
        { label: "MFA", kind: "gate" },
        { label: "Booking", kind: "restricted" },
      ],
      steps: [
        {
          say: "English",
          note: "Skip if continuing an already verified call.",
        },
        {
          say: "I'd like to book an appointment at branch 101 next Tuesday at 2 PM.",
          note: "If unverified, MFA runs first (use Alex Rivard or Sam Nguyen + OTP 123456).",
        },
        {
          say: "Branch 101, next Tuesday at 2 PM.",
          note: "Supply any missing detail (branch #101, #202, or #303, date, and time) if prompted.",
        },
      ],
      watchFor:
        "booking_agent automatically pulls the caller's full name from their verified profile, confirms Downtown Toronto (#101), date, time, and returns a confirmation code (PEGAS-APT-1001+).",
    },
    {
      id: "multi-intent",
      title: "Multi-Intent Priority Queue (Signature Flow)",
      tag: "Orchestration Showcase",
      tagClass: "tag-featured",
      goal: "Ask a public question AND restricted requests in one sentence to showcase priority ordering: unrestricted first, then MFA, then restricted tasks.",
      route: [
        { label: "Language", kind: "gate" },
        { label: "Intent", kind: "gate" },
        { label: "Knowledge", kind: "public" },
        { label: "MFA", kind: "gate" },
        { label: "Profile", kind: "restricted" },
        { label: "Booking", kind: "restricted" },
      ],
      steps: [
        {
          say: "English",
          note: "Select language.",
        },
        {
          say: "What's your 1-year GIC rate, and I also want to check my savings balance and book a visit to branch 303 on Friday at 11 AM.",
          note: "Packs general_knowledge + profile_information + book_appointment into a single turn.",
        },
        {
          say: "May 12, 1988 — 416-555-0100 — M5V 2T6, then SMS, then 1 2 3 4 5 6.",
          note: "Complete 2-step MFA when prompted after the GIC question is answered.",
        },
      ],
      watchFor:
        "Notice the exact handoff order in the live pipeline strip: knowledge_agent answers 5.10% (1-yr GIC) FIRST before asking for any login, then mfa_agent runs once, then profile_agent and booking_agent (North York Centre #303) complete back-to-back.",
    },
    {
      id: "multilingual",
      title: "Multilingual Conversation (FR-CA & Russian)",
      tag: "EN / FR-CA / RU",
      tagClass: "tag-lang",
      goal: "Verify end-to-end voice responses in Canadian French or Russian across specialist agents.",
      route: [
        { label: "Language", kind: "gate" },
        { label: "Intent", kind: "gate" },
        { label: "Knowledge", kind: "public" },
        { label: "MFA", kind: "gate" },
        { label: "Profile", kind: "restricted" },
      ],
      steps: [
        {
          say: "Français, s'il vous plaît.  (or: Русский, пожалуйста.)",
          note: "Start a fresh call to trigger language_agent.",
        },
        {
          say: "Quel est le taux d'intérêt du compte d'épargne à intérêt élevé?  (or: Какая процентная ставка по сберегательному счёту?)",
          note: "RAG retrieves English docs and speaks the answer naturally in the selected language (4.25%).",
        },
        {
          say: "Je veux aussi vérifier mon solde — né le 23 novembre 1992, 514-555-0199, H2X 1Y4.",
          note: "Optional: test Montreal customer Sam Nguyen (Branch #202) through MFA + Profile in French.",
        },
      ],
      watchFor:
        "Every specialist (intent, knowledge, MFA, profile) stays strictly in fr-CA or ru without leaking English prompt text or internal keys.",
    },
    {
      id: "guardrails",
      title: "Guardrails, Hesitation & Live Voice Edge Cases",
      tag: "Resilience & Safety",
      tagClass: "tag-public",
      goal: "Stress-test hallucination prevention, hesitation handling, mid-MFA correction/channel switch, and voice barge-in.",
      route: [
        { label: "Intent", kind: "gate" },
        { label: "Knowledge", kind: "public" },
        { label: "MFA", kind: "gate" },
      ],
      steps: [
        {
          say: "Umm… hold on, let me think for a second.",
          note: "Tests hesitation handling — intent_analyzer waits patiently instead of guessing an intent.",
        },
        {
          say: "Do you offer auto loans or cryptocurrency trading?",
          note: "Tests KB boundary — knowledge_agent refuses to invent rates not present in the 10 docs.",
        },
        {
          say: "Actually, switch my verification code to Email instead of SMS.  (or interrupt mid-sentence while Pegas is speaking)",
          note: "During MFA you can switch SMS ↔ Email, correct wrong PII mid-flow, or speak over the agent to test barge-in.",
        },
      ],
      watchFor:
        "Out-of-scope questions receive an honest 'I don't have that information' reply (no fabricated rates). Speaking during audio playback triggers immediate barge-in interruption.",
    },
  ],

  kbCategories: [
    {
      name: "Accounts & Savings",
      topics: [
        {
          title: "Everyday Chequing",
          summary: "Monthly fee waivers, student/senior eligibility, and transaction inclusions.",
          sample: "How do I avoid the monthly fee on Everyday Chequing?",
          facts: [
            "$0/month with a $3,000 CAD minimum daily balance; otherwise $10.95/month.",
            "$0/month for students and seniors aged 60+.",
            "Includes unlimited Interac e-Transfers and unlimited debit transactions.",
          ],
        },
        {
          title: "High-Interest Savings (HISA)",
          summary: "Savings interest rate, calculation schedule, and account fees.",
          sample: "What interest rate does the High-Interest Savings Account pay?",
          facts: [
            "4.25% annual interest rate.",
            "Calculated daily and paid monthly.",
            "No monthly fee and no minimum balance.",
          ],
        },
        {
          title: "GICs & Registered Plans",
          summary: "1-year and 3-year non-redeemable GIC rates and registered plan eligibility.",
          sample: "What are your GIC rates and can I hold them in a TFSA or FHSA?",
          facts: [
            "1-year non-redeemable GIC: 5.10% annual interest ($500 CAD minimum).",
            "3-year non-redeemable GIC: 4.75% annual interest.",
            "Available inside TFSA, RRSP, and FHSA accounts.",
          ],
        },
      ],
    },
    {
      name: "Credit Cards",
      topics: [
        {
          title: "Cashback Visa",
          summary: "No-fee everyday cashback card rates and reward categories.",
          sample: "What cashback categories and APR does the Cashback Visa have?",
          facts: [
            "$0 annual fee and 20.99% purchase APR.",
            "3% cashback on groceries and gas.",
            "1% unlimited cashback on all other purchases.",
          ],
        },
        {
          title: "Horizon World Elite Mastercard",
          summary: "Travel rewards card fee waiver, earn rate, lounge passes, and insurance.",
          sample: "Does the Horizon World Elite card include airport lounge passes?",
          facts: [
            "$120 annual fee (waived first year for Pegas Premier Gold members).",
            "2x Pegas Travel Points on dining and travel.",
            "4 complimentary airport lounge passes/year + comprehensive travel medical insurance.",
          ],
        },
      ],
    },
    {
      name: "Lending & Mortgages",
      topics: [
        {
          title: "Mortgages",
          summary: "5-year fixed closed and 5-year variable closed mortgage rates.",
          sample: "Compare your 5-year fixed and 5-year variable mortgage rates.",
          facts: [
            "5-year fixed closed mortgage: 4.49% APR.",
            "5-year variable closed mortgage: 4.75% APR (Pegas Prime minus 0.50%).",
          ],
        },
        {
          title: "Personal Line of Credit",
          summary: "Variable borrowing rate and current Pegas Prime benchmark.",
          sample: "What is Pegas Prime and what rate does a Personal Line of Credit start at?",
          facts: [
            "Pegas Prime rate is 5.25%.",
            "Variable rate starts at Pegas Prime + 1.50% (6.75% APR).",
          ],
        },
      ],
    },
    {
      name: "Branches, Limits & About Pegas",
      topics: [
        {
          title: "Branches & Hours",
          summary: "Locations, street addresses, and weekday/weekend hours for all 3 branches.",
          sample: "Where is branch 303 located and is it open on Saturday?",
          facts: [
            "#101 Downtown Toronto — 100 King St W (Mon–Fri 9–5, Sat 10–3, Sun closed).",
            "#202 Montreal Peel — 1250 Rene-Levesque Blvd W (Mon–Fri 9–5, Sat 10–2, Sun closed).",
            "#303 North York Centre — 5000 Yonge St (Mon–Fri 9:30–6, Sat 10–4, Sun closed).",
          ],
        },
        {
          title: "e-Transfer & ATM Limits",
          summary: "Interac e-Transfer sending limits and domestic/international ATM fees.",
          sample: "How much can I send per day by e-Transfer, and what are ATM fees?",
          facts: [
            "Interac e-Transfer limit: $3,000 per transfer, $10,000 per day ($0 fee on Everyday Chequing).",
            "Pegas ATMs: free ($0).",
            "Other Canadian bank ATMs: $2.00 · International ATMs: $5.00.",
          ],
        },
        {
          title: "About Pegas Bank",
          summary: "CDIC deposit protection and 24/7 phone & live voice support.",
          sample: "Are deposits insured by CDIC, and what are your phone support hours?",
          facts: [
            "Canadian retail and digital bank.",
            "CDIC member: eligible deposits protected up to $100,000 CAD per insured category.",
            "Telephone and live voice banking support is available 24/7.",
          ],
        },
      ],
    },
  ],

  notInKnowledgeBase: [
    "Auto loans & car financing",
    "Business / commercial accounts",
    "Wire transfer fees & SWIFT codes",
    "Foreign exchange (FX) rates",
    "Cryptocurrency or stock brokerage",
    "Lost/stolen card replacement",
  ],

  testData: {
    customers: [
      {
        fullName: "Alex Rivard",
        tier: "Pegas Premier Gold",
        tierStyle: "gold",
        dob: "1988-05-12",
        dobSpoken: "May 12, 1988",
        phone: "+1 416-555-0100",
        postal: "M5V 2T6",
        email: "alex.rivard@example.com",
        homeBranch: "#101 Downtown Toronto",
        accounts: [
          { type: "Everyday Chequing", masked: "...4401", balance: "$4,820.50 CAD", negative: false },
          { type: "High-Interest Savings", masked: "...8812", balance: "$25,400.00 CAD", negative: false },
          {
            type: "Cashback Visa",
            masked: "...9014",
            balance: "-$340.25 CAD",
            meta: "$15,000.00 limit",
            negative: true,
          },
        ],
      },
      {
        fullName: "Sam Nguyen",
        tier: "Pegas Classic Silver",
        tierStyle: "silver",
        dob: "1992-11-23",
        dobSpoken: "November 23, 1992",
        phone: "+1 514-555-0199",
        postal: "H2X 1Y4",
        email: "sam.nguyen@example.com",
        homeBranch: "#202 Montreal Peel",
        accounts: [
          { type: "Everyday Chequing", masked: "...1109", balance: "$1,250.75 CAD", negative: false },
          { type: "High-Interest Savings", masked: "...3320", balance: "$8,900.00 CAD", negative: false },
        ],
      },
    ],
    otp: {
      code: "123456",
      channels: "SMS (masked phone) or Email (masked address)",
      maxAttempts: "3 failed attempts triggers account verification lockout",
      note: "Any 6-digit code other than 123456 fails verification.",
    },
    branches: [
      {
        code: "#101",
        name: "Pegas Bank Downtown Toronto",
        address: "100 King St W, Toronto, ON M5X 1A9",
        hours: "Mon–Fri 9:00 AM–5:00 PM · Sat 10:00 AM–3:00 PM · Sun Closed",
      },
      {
        code: "#202",
        name: "Pegas Bank Montreal Peel",
        address: "1250 Rene-Levesque Blvd W, Montreal, QC H3B 4W8",
        hours: "Mon–Fri 9:00 AM–5:00 PM · Sat 10:00 AM–2:00 PM · Sun Closed",
      },
      {
        code: "#303",
        name: "Pegas Bank North York Centre",
        address: "5000 Yonge St, North York, ON M2N 7E9",
        hours: "Mon–Fri 9:30 AM–6:00 PM · Sat 10:00 AM–4:00 PM · Sun Closed",
      },
    ],
    languages: [
      { code: "en", label: "English" },
      { code: "fr-CA", label: "Français canadien (Canadian French)" },
      { code: "ru", label: "Русский (Russian)" },
    ],
  },
};
