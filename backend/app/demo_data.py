"""Demo content: agents, knowledge base, live-call scenarios and a generator
for realistic historical calls.

Historical calls are *generated transcripts*, not generated scores: each one
is pushed through the same analysis pipeline as a live call, so every number
on the dashboard is computed by the real models.
"""

from __future__ import annotations

import random

from .ai.intent_data import SEED

AGENTS = [
    ("ag_priya", "Priya Sharma", "Billing", ["en-IN", "hi-IN"], 0.92),
    ("ag_rahul", "Rahul Mehta", "Billing", ["en-IN", "hi-IN", "gu-IN"], 0.70),
    ("ag_ananya", "Ananya Iyer", "Technical", ["en-IN", "ta-IN"], 0.85),
    ("ag_vikram", "Vikram Singh", "Technical", ["en-IN", "hi-IN"], 0.45),
    ("ag_neha", "Neha Patel", "Retention", ["en-IN", "gu-IN", "hi-IN"], 0.88),
    ("ag_arjun", "Arjun Reddy", "Retention", ["en-IN", "te-IN"], 0.60),
    ("ag_sneha", "Sneha Kulkarni", "Orders", ["en-IN", "mr-IN"], 0.78),
    ("ag_kabir", "Kabir Khan", "Orders", ["en-IN", "hi-IN"], 0.55),
]

KNOWLEDGE = [
    ("Duplicate charge investigation", "Billing", ["double charge", "charged twice", "duplicate"],
     "If a customer reports being charged twice, check the payment ledger for two captures with the same order ID. Confirmed duplicates are reversed with a billing correction (BC ticket) and the customer receives the credit in 5-7 working days. Share the BC reference number on the call."),
    ("Understanding the monthly invoice", "Billing", ["invoice", "bill", "gst", "late fee"],
     "Walk the customer through plan rental, add-ons, one-time charges and 18% GST. Late fees are waived once per 12 months if the payment was delayed by under 7 days. Pro-rated charges appear after a mid-cycle plan change."),
    ("Refund timelines by payment method", "Refunds", ["refund", "money back", "reversal"],
     "UPI and wallet refunds: 1-3 working days. Debit/credit card: 5-7 working days. Net banking: 3-5 working days. If the refund is past the timeline, raise a priority refund-trace ticket and share the ARN (acquirer reference number) so the bank can trace it."),
    ("Return and refund eligibility", "Refunds", ["return policy", "replacement", "defective"],
     "Items can be returned within 10 days of delivery if unused and in original packaging. Defective or damaged items qualify for free replacement or full refund. Store credit is optional, never mandatory."),
    ("Failed payment but amount debited", "Payments", ["payment failed", "debited", "upi", "transaction failed"],
     "Failed transactions where money was debited auto-reverse to the source account within 3-5 working days. Ask for the UTR/transaction ID. If older than 5 days, raise a payment reconciliation ticket. Never ask for card number, CVV or OTP."),
    ("Card declined at checkout", "Payments", ["card declined", "checkout", "payment gateway"],
     "Common causes: international transactions disabled, card limit reached, incorrect billing PIN code, or bank risk checks. Suggest trying UPI or net banking, or contacting the issuing bank to enable online transactions."),
    ("Broadband not working - first-line troubleshooting", "Technical", ["internet", "wifi", "router", "broadband", "slow"],
     "1) Check the router LOS light: red means fibre issue, book a technician. 2) Power-cycle the router for 30 seconds. 3) Run a line test from the admin console. 4) If an area outage is active, share the ETA. Offer a pro-rated credit for outages over 24 hours."),
    ("Mobile app crashing", "Technical", ["app crash", "app", "loading", "update"],
     "Ask for app version and phone model. Steps: update to the latest version, clear app cache, reinstall. Known issue: version 5.2.1 crashes on Android 14 at launch; fix released in 5.2.2."),
    ("No network signal", "Technical", ["signal", "network", "calls dropping", "data not working"],
     "Check for a tower outage on the coverage map. Ask the customer to toggle airplane mode, check APN settings, and re-insert the SIM. Raise a network complaint with the location PIN code if the issue persists."),
    ("Password reset and account unlock", "Account", ["password", "login", "locked", "otp"],
     "Verify the customer with registered mobile number and date of birth. Trigger a reset link from the admin console. Accounts lock for 30 minutes after 5 failed attempts; agents can unlock early after verification. Never ask the customer to read out an OTP."),
    ("Suspected account compromise", "Account", ["hacked", "unauthorised", "someone else logged in"],
     "Immediately force log-out of all sessions, reset credentials, and enable two-factor authentication. Raise a security incident ticket. Reassure the customer that payment methods are tokenised and not visible to anyone."),
    ("Changing registered mobile number or email", "Account", ["change number", "change email", "kyc"],
     "Requires verification via the old number or a KYC document upload. The change takes effect within 24 hours and a confirmation is sent to both old and new contact."),
    ("Cancellation and retention offers", "Retention", ["cancel", "close account", "switch provider", "port out"],
     "Always ask the reason for cancelling. Price: offer 20% off for 3 months. Service quality: offer a priority technician visit. Moving: offer the relocation service. If the customer still wants to cancel, process it and confirm the final bill date."),
    ("Stopping auto-renewal", "Retention", ["auto renewal", "subscription", "unsubscribe", "free trial"],
     "Auto-renewal can be turned off from Settings > Subscription or by the agent. The plan stays active until the end of the paid period. Free-trial cancellations before the trial end are never charged."),
    ("Order tracking and delivery delays", "Orders", ["where is my order", "tracking", "delivery", "delayed", "courier"],
     "Share the courier name and AWB number. Delays over 3 days beyond the promised date qualify for free delivery on the next order. If tracking says delivered but the customer did not receive it, raise a non-delivery claim within 48 hours."),
    ("Damaged, wrong or missing items", "Orders", ["damaged", "wrong item", "missing item"],
     "Ask for photos via the app. Approve replacement instantly for orders under Rs 5,000; above that, a quality check pickup is scheduled within 48 hours."),
    ("Plan comparison and upgrades", "Plans", ["upgrade", "plan", "data", "premium", "family plan"],
     "Upgrades apply immediately with pro-rated billing. Annual billing saves 15%. Family plan adds up to 4 members at Rs 199 each. Downgrades take effect from the next billing cycle."),
    ("Complaint handling and escalation matrix", "Escalations", ["complaint", "manager", "supervisor", "escalate", "consumer court"],
     "Acknowledge, apologise and log a complaint with a reference number. Level 1: team lead callback within 4 hours. Level 2: nodal officer within 48 hours. Mention the grievance portal only if the customer asks. Do not argue or make guarantees."),
    ("Store hours and service centres", "General", ["working hours", "store", "service centre", "open"],
     "Support is available 24x7 by phone and chat. Stores are open 10am-8pm Monday to Saturday and 11am-6pm on Sunday. Service-centre visits need an appointment booked in the app."),
    ("Warranty and installation", "General", ["warranty", "installation", "repair"],
     "All devices have a 1-year manufacturer warranty, extendable to 3 years. Free installation is included for broadband and DTH within 48 hours of purchase."),
]

# Problem detail, agent probing question, solution, ownership line, customer follow-up
INTENT_SCRIPT: dict[str, dict[str, list[str]]] = {
    "billing_dispute": {
        "detail": ["I can see two payments of 799 rupees on the 3rd.", "Last month it was 599 and now it's 1,150.", "There's a charge called value pack that I never activated."],
        "probe": ["Could you tell me the invoice date you're looking at?", "Which charge on the bill don't you recognise?", "Was this on your card or through UPI auto-pay?"],
        "solution": ["I've raised a billing correction for the duplicate 799 and it will be credited back in 5 to 7 working days.", "I have removed the value pack and applied a credit of 551 rupees to your next bill.", "I've processed the reversal; you'll receive an SMS with the reference number."],
    },
    "refund_request": {
        "detail": ["I returned the shoes on the 12th and nothing has come back yet.", "The order was cancelled by you, not me, so I want the full amount.", "It's been 12 days already."],
        "probe": ["May I have the order number please?", "Was the original payment by card or UPI?", "Did you receive a pickup confirmation?"],
        "solution": ["I've checked and the refund was initiated on the 14th; I've raised a priority trace and you'll receive the ARN by SMS today.", "I have processed a full refund of 2,499 to your original payment method.", "I will escalate the refund to our payments team and the amount should reflect within 48 hours."],
    },
    "payment_failure": {
        "detail": ["The UPI app shows debited but your app says payment failed.", "I tried three times and my card was declined every time.", "Money is gone but the recharge didn't happen."],
        "probe": ["Could you share the UTR or transaction ID?", "Which bank's card are you using?", "What time did you make the payment?"],
        "solution": ["I can see the failed transaction; it will auto-reverse in 3 to 5 working days, and I've applied the recharge manually so your service continues.", "I've raised a payment reconciliation ticket and you'll receive the update within 24 hours.", "Please try net banking for now; I've also flagged the gateway error to our tech team."],
    },
    "technical_issue": {
        "detail": ["The router light is red and nothing loads.", "It crashes as soon as I open the app.", "Speed test shows 2 mbps on a 100 mbps plan."],
        "probe": ["Is the LOS light on the router red or blinking?", "Which phone model and app version are you on?", "Have you tried restarting the router?"],
        "solution": ["Please restart the router for 30 seconds; I've also run a line test and booked a technician for tomorrow between 10 and 12.", "Please update the app to version 5.2.2, that fixes the crash.", "I've reset your port from our side, could you check the speed again now?"],
    },
    "account_access": {
        "detail": ["It says my account is locked.", "The OTP never comes to my phone.", "I changed my phone and now I can't get in."],
        "probe": ["Can you confirm your registered mobile number please?", "When did you last log in successfully?", "Are you trying from the app or the website?"],
        "solution": ["I've unlocked your account and sent a password reset link to your registered email.", "I've updated your number and you'll receive the OTP on the new number now.", "I've reset the two-factor setup; please log in and set it again."],
    },
    "cancellation": {
        "detail": ["I'm moving to another city next month.", "It's too expensive for what I'm getting.", "The service has been bad for months."],
        "probe": ["May I ask what's making you want to cancel?", "Would a lower price change your mind?", "When would you like the cancellation to take effect?"],
        "solution": ["I can offer you 20% off for the next three months, or I'll process the cancellation from the 30th if you prefer.", "We can shift your connection to the new address free of charge.", "I've processed the cancellation and your final bill will be generated on the 30th."],
    },
    "order_delivery": {
        "detail": ["It was supposed to arrive on Monday.", "The box was crushed and the mixer is broken.", "Tracking says delivered but I was home all day."],
        "probe": ["Could you share the order ID?", "Did you receive any call from the courier?", "Can you upload a photo of the damaged item in the app?"],
        "solution": ["I've raised a non-delivery claim and a replacement will be dispatched within 48 hours.", "I have approved a free replacement and the pickup is scheduled for tomorrow.", "The courier has your package; I've escalated it and you'll receive it by Thursday."],
    },
    "plan_change": {
        "detail": ["I work from home now so I need more speed.", "My family wants to join my plan.", "I want something with more data."],
        "probe": ["How many people use the connection?", "Are you on monthly or annual billing right now?", "What's your typical monthly usage?"],
        "solution": ["I've upgraded you to the 300 mbps plan; it's active now and the difference is pro-rated on your next bill.", "I can add two family members at 199 each; I've sent the invite links.", "We can move you to annual billing which saves 15%, I have applied it."],
    },
    "complaint_feedback": {
        "detail": ["I've called three times and no one has fixed it.", "The last agent hung up on me.", "This is completely unacceptable."],
        "probe": ["Could you tell me what happened on the previous calls?", "Do you have the earlier complaint number?", "When did this first start?"],
        "solution": ["I've logged a formal complaint and assigned it to my team lead, who will call you within 4 hours.", "I will personally follow up and call you tomorrow by 11 with an update.", "I've escalated this to the nodal officer and shared the complaint reference by SMS."],
    },
    "general_inquiry": {
        "detail": ["I'm planning to buy one this weekend.", "Just wanted to check before I visit.", "My friend told me about the offer."],
        "probe": ["Which city are you in?", "Is this for a new connection or an existing one?", "Which product are you interested in?"],
        "solution": ["Our store is open 11 to 6 on Sundays, and I've sent you the booking link.", "Yes, cash on delivery is available in your PIN code.", "The warranty is one year and can be extended to three; I have sent the details by SMS."],
    },
}

CUSTOMER_NAMES = ["Aarav Gupta", "Diya Nair", "Rohan Das", "Isha Joshi", "Karan Malhotra", "Meera Pillai", "Aditya Rao",
                  "Pooja Verma", "Siddharth Jain", "Tanvi Shah", "Yash Agarwal", "Nisha Bhat", "Farhan Ali", "Ritika Sen",
                  "Manish Chauhan", "Lakshmi Menon", "Harsh Vora", "Zoya Qureshi", "Dev Bansal", "Kavya Reddy"]

FRUSTRATION = ["This is really frustrating, I've wasted so much time on this.", "Honestly this is ridiculous.",
               "I'm very upset, nobody helps.", "Why does this keep happening? It's pathetic.",
               "I'm fed up of following up again and again."]
ANGER = ["I want to speak to your manager right now.", "This is the third time I'm calling, I'll take this to the consumer court.",
         "Worst service ever, I'm going to cancel my account and post this on twitter.", "Bakwas service hai, I want to escalate this."]
HAPPY = ["Okay, that works, thank you so much.", "Perfect, thanks a lot for sorting this out.", "Great, that's really helpful.",
         "Thank you, problem solved.", "Accha, that's all good then, dhanyavad."]
UNHAPPY = ["That doesn't really solve my problem.", "Fine, but I'm not happy about this.", "I'll wait, but if it's not done I'm cancelling.",
           "Okay whatever, I don't have a choice."]


def generate_call(rng: random.Random, intent: str, agent_skill: float, agent_name: str) -> dict:
    """Return {'turns': [(speaker, text, offset_ms)], 'mood', 'language'}."""
    q = max(0.05, min(0.98, agent_skill + rng.uniform(-0.15, 0.15)))
    mood = rng.choices(["calm", "frustrated", "angry"], weights=[0.5, 0.33, 0.17])[0]
    script = INTENT_SCRIPT[intent]
    first = agent_name.split()[0]
    turns: list[tuple[str, str]] = []
    a = lambda text: turns.append(("agent", text))  # noqa: E731
    c = lambda text: turns.append(("customer", text))  # noqa: E731

    opening = []
    if rng.random() < 0.6 + 0.4 * q:
        opening.append(rng.choice(["Hello, thank you for calling VaaniTel support.", "Good morning, welcome to VaaniTel.", "Namaste, thank you for contacting VaaniTel."]))
    if rng.random() < q:
        opening.append(f"My name is {first}.")
    opening.append(rng.choice(["How may I help you today?", "How can I help you?", "What can I do for you?"]))
    a(" ".join(opening))
    c(rng.choice(SEED[intent]).capitalize() + ".")
    if mood != "calm":
        c(rng.choice(FRUSTRATION))
    if rng.random() < 0.3 + 0.6 * q:
        a(rng.choice(["Before I check, could you please verify your registered mobile number?", "May I have your order ID to verify the account?", "Could you confirm the registered email on the account?"]))
        c(rng.choice(["Yes, it's the same number I'm calling from.", "Sure, it's on the screen, go ahead.", "Okay, I've shared it."]))
    upset = mood != "calm"
    if upset and rng.random() < q:
        a(rng.choice(["I completely understand how frustrating this must be, and I'm sorry for the trouble.", "I'm really sorry about this, I can imagine how annoying it is.", "I understand, and I apologise for the inconvenience."]))
    elif upset and rng.random() < (1 - q) * 0.5:
        a(rng.choice(["Please calm down, sir.", "That's our policy, I can't change it.", "You should have called earlier."]))
    for _ in range(1 + int(q * 2)):
        a(rng.choice(script["probe"]))
        c(rng.choice(script["detail"]))
    if rng.random() < q:
        a(rng.choice(["Just to confirm, the issue is with the charge you mentioned and you'd like it fixed today, right?", "If I understand correctly, you were expecting this resolved already, is that right?", "So the issue is that it still isn't working after the last complaint?"]))
        c("Yes, exactly.")
    if mood == "angry" or (upset and rng.random() < 0.3):
        c(rng.choice(ANGER))
        if rng.random() < q:
            a("I hear you, and I'm going to take ownership of this myself right now.")
    if rng.random() < 0.45:
        a("May I place you on a brief hold while I check this?" if rng.random() < q else "One minute, hold on.")
        c("Okay.")
        if rng.random() < q:
            a("Thank you for holding.")
    escalate_transfer = mood == "angry" and q < 0.5 and rng.random() < 0.6
    if escalate_transfer:
        a("I'm transferring you to my supervisor who can help further.")
        c(rng.choice(UNHAPPY))
    else:
        solved = rng.random() < 0.45 + 0.5 * q
        if solved:
            a(rng.choice(script["solution"]))
            if rng.random() < q:
                a(rng.choice(["I'll make sure this is followed up and I'll call you if anything changes.", "Let me take care of the follow-up from my side."]))
            if rng.random() < (1 - q) * 0.25:
                a("I guarantee this will never happen again.")
            c(rng.choice(HAPPY) if rng.random() < 0.5 + 0.45 * q else rng.choice(UNHAPPY))
        else:
            a(rng.choice(["I'm not able to see anything wrong from my side.", "You'll have to wait for the system to update.", "Please call back after 48 hours."]))
            c(rng.choice(UNHAPPY))
    if rng.random() < 0.3 + 0.6 * q:
        a(rng.choice(["Is there anything else I can help you with today?", "Does that resolve your issue?"]))
        c(rng.choice(["No, that's all.", "No, thanks.", "That's it for now."]))
    if rng.random() < 0.4 + 0.6 * q:
        a(rng.choice(["Thank you for calling VaaniTel, have a great day.", "Thank you for your time, take care.", "Have a good day, goodbye."]))

    offset, timed = 0, []
    for speaker, text in turns:
        timed.append((speaker, text, offset))
        offset += int(len(text.split()) / 2.2 * 1000) + rng.randint(1500, 6000)
        if "hold" in text.lower() and speaker == "agent" and "thank" not in text.lower():
            offset += rng.randint(40_000, 150_000)
    return {"turns": timed, "mood": mood, "quality": q}


SCENARIOS = [
    {
        "id": "double-charge-turnaround",
        "title": "Double charge: angry to happy",
        "description": "Frustrated customer charged twice. A strong agent shows empathy, verifies, fixes it and closes well. Watch sentiment recover and the QA checklist fill in.",
        "language": "en-IN",
        "customer_name": "Rohan Das",
        "script": [
            ("agent", "Hello, thank you for calling VaaniTel. My name is Priya, how may I help you today?"),
            ("customer", "Hi. I've been charged twice for my broadband bill this month and honestly this is really frustrating."),
            ("agent", "I completely understand how frustrating that must be, and I'm sorry about this. Could you please verify your registered mobile number for me?"),
            ("customer", "It's 98765 43210, the same one I'm calling from."),
            ("agent", "Thank you. Could you tell me the date and amount of the two payments you're seeing?"),
            ("customer", "Both are 799 rupees on the 3rd. One by UPI auto pay and one from my card."),
            ("agent", "Just to confirm, you were charged 799 twice on the 3rd, once via UPI and once on the card, is that right?"),
            ("customer", "Yes, exactly. I don't want to keep chasing this."),
            ("agent", "May I place you on a brief hold while I check the payment ledger?"),
            ("customer", "Okay."),
            ("agent", "Thank you for holding. I can see the duplicate capture. I've raised a billing correction and the 799 will be credited back to your card in 5 to 7 working days."),
            ("agent", "I'll make sure this is followed up, and you'll receive an SMS with the reference number in a few minutes."),
            ("customer", "Okay, that works. Thank you so much, that was quick."),
            ("agent", "Does that resolve your issue? Is there anything else I can help you with today?"),
            ("customer", "No, that's all. Thanks a lot."),
            ("agent", "Thank you for calling VaaniTel, have a great day."),
        ],
    },
    {
        "id": "outage-escalation",
        "title": "Repeat outage: escalation risk",
        "description": "Third call about a broadband outage with a weak agent. Triggers escalation alerts, compliance flags (a guarantee and a card number read out, auto-redacted) and coaching prompts.",
        "language": "en-IN",
        "customer_name": "Karan Malhotra",
        "script": [
            ("agent", "Yes, tell me."),
            ("customer", "My internet has been down for two days. This is the third time I'm calling about this."),
            ("agent", "What is your account number?"),
            ("customer", "I already gave it twice before! Fine, and you can charge the technician visit to my card 4111 1111 1111 1111."),
            ("agent", "One minute, hold on."),
            ("customer", "Nobody helps in this company. It's pathetic."),
            ("agent", "Please calm down, sir. There's an outage in your area."),
            ("customer", "I want to speak to your manager right now. I'm fed up and I'll take this to the consumer court."),
            ("agent", "I guarantee it will be fixed by today."),
            ("customer", "You people said the same thing yesterday. Worst service ever, I'm going to cancel my account."),
            ("agent", "I'm transferring you to my supervisor who can help further."),
        ],
    },
    {
        "id": "refund-hinglish",
        "title": "Refund delay (Hinglish)",
        "description": "Customer mixes Hindi and English about a delayed refund. Shows the intent model and sentiment lexicon handling Hinglish, plus knowledge-base suggestions.",
        "language": "hi-IN",
        "customer_name": "Pooja Verma",
        "script": [
            ("agent", "Namaste, thank you for calling VaaniTel. Main Neha bol rahi hoon, how can I help you?"),
            ("customer", "Namaste. Mera refund abhi tak nahi aaya, it has been twelve days. Refund status kya hai?"),
            ("agent", "I understand, I'm sorry for the delay. May I have the order number please to verify?"),
            ("customer", "Order number 45210. Bahut pareshan ho gayi hoon, I keep checking my bank."),
            ("agent", "Was the original payment by card or UPI?"),
            ("customer", "Debit card se kiya tha."),
            ("agent", "Just to confirm, the refund for order 45210 to your debit card has not reflected after twelve days, right?"),
            ("customer", "Haan, exactly."),
            ("agent", "I've checked and the refund was initiated on the 14th. I've raised a priority trace and you'll receive the ARN by SMS today so your bank can trace it."),
            ("customer", "Accha, that's helpful. Dhanyavad."),
            ("agent", "Is there anything else I can help you with?"),
            ("customer", "Nahi, bas itna hi. Thank you."),
            ("agent", "Thank you for calling, have a great day."),
        ],
    },
    {
        "id": "plan-upgrade",
        "title": "Plan upgrade: smooth sales call",
        "description": "A calm customer wants more speed for work from home. Shows intent detection for plan changes and the next-best-action playbook.",
        "language": "en-IN",
        "customer_name": "Tanvi Shah",
        "script": [
            ("agent", "Good morning, welcome to VaaniTel. This is Ananya, how can I help you?"),
            ("customer", "Hi Ananya, I'd like to upgrade my plan. I work from home now and the speed isn't enough."),
            ("agent", "Sure, I'd be happy to help. Could you confirm the registered email on the account?"),
            ("customer", "It's tanvi dot shah at gmail dot com."),
            ("agent", "Thank you. How many people use the connection, and are you on monthly or annual billing?"),
            ("customer", "Three of us, and it's monthly right now."),
            ("agent", "So the issue is you need more speed for video calls with three users, is that right?"),
            ("customer", "Yes, that's right."),
            ("agent", "I'd suggest the 300 mbps plan. On annual billing you save 15 percent. I have upgraded you; it's active now and the difference is pro-rated on your next bill."),
            ("customer", "Perfect, that's really helpful. Thanks!"),
            ("agent", "Does that resolve everything for you today?"),
            ("customer", "Yes, all good."),
            ("agent", "Thank you for choosing VaaniTel, have a wonderful day."),
        ],
    },
]
