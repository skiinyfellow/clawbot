from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, PageBreak
from reportlab.lib.styles import getSampleStyleSheet

doc = SimpleDocTemplate("/home/node/a0/workspace/c2a978d1-e9c7-41cb-931a-3360100007ca-workspace/output/kucoin_api_guide.pdf", pagesize=letter)
styles = getSampleStyleSheet()
story = []

# Title
title = Paragraph("KuCoin API Setup Guide", styles['Title'])
story.append(title)
story.append(Spacer(1, 20))

subtitle = Paragraph("How to Create API Keys for CLAWBOT Trading", styles['Heading2'])
story.append(subtitle)
story.append(Spacer(1, 30))

# Section 1
story.append(Paragraph("Step 1: Log In to KuCoin", styles['Heading1']))
story.append(Spacer(1, 10))
story.append(Paragraph("1. Go to <a href='https://www.kucoin.com'>kucoin.com</a> and log in", styles['Normal']))
story.append(Paragraph("2. If you don't have an account, create one first", styles['Normal']))
story.append(Spacer(1, 20))

# Section 2
story.append(Paragraph("Step 2: Navigate to API Management", styles['Heading1']))
story.append(Spacer(1, 10))
story.append(Paragraph("1. Click on your profile icon in the top-right corner", styles['Normal']))
story.append(Paragraph("2. Select 'API Management' from the menu", styles['Normal']))
story.append(Spacer(1, 20))

# Section 3
story.append(Paragraph("Step 3: Create New API Key", styles['Heading1']))
story.append(Spacer(1, 10))
story.append(Paragraph("1. Click 'Create API'", styles['Normal']))
story.append(Paragraph("2. Enter a name (e.g., 'CLAWBOT')", styles['Normal']))
story.append(Paragraph("3. Set permissions:", styles['Normal']))
story.append(Paragraph("&nbsp;&nbsp;&bull; <b>General</b> - Enable (read data)", styles['Normal']))
story.append(Paragraph("&nbsp;&nbsp;&bull; <b>Spot Trading</b> - Enable (REQUIRED)", styles['Normal']))
story.append(Paragraph("&nbsp;&nbsp;&bull; <b>Contract Trading</b> - Disable", styles['Normal']))
story.append(Paragraph("&nbsp;&nbsp;&bull; <b>Withdraw</b> - DISABLE (security)", styles['Normal']))
story.append(Spacer(1, 20))

# Section 4
story.append(Paragraph("Step 4: Security Verification", styles['Heading1']))
story.append(Spacer(1, 10))
story.append(Paragraph("KuCoin requires verification:", styles['Normal']))
story.append(Paragraph("&nbsp;&nbsp;&bull; Email verification code", styles['Normal']))
story.append(Paragraph("&nbsp;&nbsp;&bull; Google Authenticator (2FA)", styles['Normal']))
story.append(Spacer(1, 20))

# Section 5
story.append(Paragraph("Step 5: Get Your API Credentials", styles['Heading1']))
story.append(Spacer(1, 10))
story.append(Paragraph("After verification, you will see:", styles['Normal']))
story.append(Paragraph("&nbsp;&nbsp;&bull; <b>API Key</b> - Copy this", styles['Normal']))
story.append(Paragraph("&nbsp;&nbsp;&bull; <b>API Secret</b> - Copy ONCE (won't show again)", styles['Normal']))
story.append(Paragraph("&nbsp;&nbsp;&bull; <b>API Passphrase</b> - You created this, copy it", styles['Normal']))
story.append(Spacer(1, 20))

# Section 6
story.append(Paragraph("Step 6: Update CLAWBOT Configuration", styles['Heading1']))
story.append(Spacer(1, 10))
story.append(Paragraph("Open <b>clawbot_live.py</b> and update:", styles['Normal']))
story.append(Spacer(1, 10))
code = Paragraph("""EXCHANGE = 'kucoin'<br/>
KUCOIN_API_KEY = 'YOUR_KUCOIN_API_KEY'<br/>
KUCOIN_API_SECRET = 'YOUR_KUCOIN_API_SECRET'<br/>
KUCOIN_PASSPHRASE = 'YOUR_PASSPHRASE'""", styles['Code'])
story.append(code)
story.append(Spacer(1, 20))

# Warning
story.append(Paragraph("Security Notice", styles['Heading1']))
story.append(Spacer(1, 10))
story.append(Paragraph("<b>NEVER</b> share your API Secret or Passphrase!", styles['Normal']))
story.append(Paragraph("Never enable 'Withdraw' permission for trading bots", styles['Normal']))
story.append(Paragraph("If compromised, delete the API key immediately", styles['Normal']))
story.append(Spacer(1, 20))

# Page Break
story.append(PageBreak())

# Troubleshooting
story.append(Paragraph("Troubleshooting", styles['Heading1']))
story.append(Spacer(1, 10))
story.append(Paragraph("<b>Invalid credentials:</b><br/>&nbsp;&nbsp;Check API Key, Secret, and Passphrase are correct", styles['Normal']))
story.append(Spacer(1, 5))
story.append(Paragraph("<b>Permission denied:</b><br/>&nbsp;&nbsp;Ensure Spot Trading is enabled", styles['Normal']))
story.append(Spacer(1, 5))
story.append(Paragraph("<b>Passphrase error:</b><br/>&nbsp;&nbsp;This is the passphrase YOU created for the API", styles['Normal']))
story.append(Spacer(1, 20))

# Tips
story.append(Paragraph("Tips", styles['Heading1']))
story.append(Spacer(1, 10))
story.append(Paragraph("&bull; Start with $10 test funds first", styles['Normal']))
story.append(Paragraph("&bull; Monitor the first few trades manually", styles['Normal']))
story.append(Paragraph("&bull; KuCoin has 1800 requests/minute limit", styles['Normal']))
story.append(Paragraph("&bull; Keep your API credentials secure", styles['Normal']))

doc.build(story)
print("PDF created: /home/node/a0/workspace/c2a978d1-e9c7-41cb-931a-3360100007ca-workspace/output/kucoin_api_guide.pdf")
