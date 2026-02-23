from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, PageBreak
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import inch

doc = SimpleDocTemplate("/home/node/a0/workspace/c2a978d1-e9c7-41cb-931a-3360100007ca-workspace/output/gate_io_api_guide.pdf", pagesize=letter)
styles = getSampleStyleSheet()
story = []

# Title
title = Paragraph("Gate.io API Setup Guide", styles['Title'])
story.append(title)
story.append(Spacer(1, 20))

# Subtitle
subtitle = Paragraph("How to Create API Keys for CLAWBOT Trading", styles['Heading2'])
story.append(subtitle)
story.append(Spacer(1, 30))

# Section 1
story.append(Paragraph("Step 1: Log In to Gate.io", styles['Heading1']))
story.append(Spacer(1, 10))
story.append(Paragraph("1. Go to <a href='https://www.gate.io'>gate.io</a> and log in to your account", styles['Normal']))
story.append(Paragraph("2. If you don't have an account, create one first", styles['Normal']))
story.append(Spacer(1, 20))

# Section 2
story.append(Paragraph("Step 2: Navigate to API Management", styles['Heading1']))
story.append(Spacer(1, 10))
story.append(Paragraph("1. Hover over your profile icon in the top-right corner", styles['Normal']))
story.append(Paragraph("2. Click on 'API Management' from the dropdown menu", styles['Normal']))
story.append(Spacer(1, 20))

# Section 3
story.append(Paragraph("Step 3: Create New API Key", styles['Heading1']))
story.append(Spacer(1, 10))
story.append(Paragraph("1. Click the 'Create API' button", styles['Normal']))
story.append(Paragraph("2. Enter a name for your API key (e.g., 'CLAWBOT_TRADING')", styles['Normal']))
story.append(Paragraph("3. Set permissions:", styles['Normal']))
story.append(Paragraph("&nbsp;&nbsp;&bull; <b>Read</b> - Enable (for fetching data)", styles['Normal']))
story.append(Paragraph("&nbsp;&nbsp;&bull; <b>Spot Trading</b> - Enable (REQUIRED)", styles['Normal']))
story.append(Paragraph("&nbsp;&nbsp;&bull; <b>Futures Trading</b> - Disable (not needed)", styles['Normal']))
story.append(Paragraph("&nbsp;&nbsp;&bull; <b>Withdrawal</b> - DISABLE (security)", styles['Normal']))
story.append(Spacer(1, 20))

# Section 4
story.append(Paragraph("Step 4: Security Verification", styles['Heading1']))
story.append(Spacer(1, 10))
story.append(Paragraph("Gate.io will require verification to create API keys:", styles['Normal']))
story.append(Paragraph("&nbsp;&nbsp;&bull; Email verification code", styles['Normal']))
story.append(Paragraph("&nbsp;&nbsp;&bull; Google Authenticator / SMS code", styles['Normal']))
story.append(Spacer(1, 20))

# Section 5
story.append(Paragraph("Step 5: Get Your API Credentials", styles['Heading1']))
story.append(Spacer(1, 10))
story.append(Paragraph("After verification, you will see:", styles['Normal']))
story.append(Paragraph("&nbsp;&nbsp;&bull; <b>API Key</b> - Copy this (starts with 'gt...')", styles['Normal']))
story.append(Paragraph("&nbsp;&nbsp;&bull; <b>Secret Key</b> - Copy this ONCE, it won't be shown again", styles['Normal']))
story.append(Spacer(1, 20))

# Section 6
story.append(Paragraph("Step 6: Update CLAWBOT Configuration", styles['Heading1']))
story.append(Spacer(1, 10))
story.append(Paragraph("Open <b>clawbot_live.py</b> and update these values:", styles['Normal']))
story.append(Spacer(1, 10))

code_style = styles['Code']
code = Paragraph("""EXCHANGE = 'gate'<br/>
GATE_API_KEY = 'YOUR_GATE_API_KEY'<br/>
GATE_API_SECRET = 'YOUR_GATE_API_SECRET'""", code_style)
story.append(code)
story.append(Spacer(1, 20))

# Warning
story.append(Paragraph("Security Notice", styles['Heading1']))
story.append(Spacer(1, 10))
story.append(Paragraph("<b>NEVER</b> share your API Secret Key with anyone!", styles['Normal']))
story.append(Paragraph("Never enable 'Withdrawal' permission for trading bots", styles['Normal']))
story.append(Paragraph("If compromised, delete the API key immediately", styles['Normal']))
story.append(Spacer(1, 20))

# Page Break to add more info
story.append(PageBreak())

# Troubleshooting
story.append(Paragraph("Troubleshooting", styles['Heading1']))
story.append(Spacer(1, 10))
story.append(Paragraph("<b>Invalid API Key error:</b><br/>&nbsp;&nbsp;Check that you copied the key correctly", styles['Normal']))
story.append(Spacer(1, 5))
story.append(Paragraph("<b>Permission denied:</b><br/>&nbsp;&nbsp;Ensure Spot Trading is enabled", styles['Normal']))
story.append(Spacer(1, 5))
story.append(Paragraph("<b>IP restriction:</b><br/>&nbsp;&nbsp;For now, don't enable IP restriction (or add server IP)", styles['Normal']))
story.append(Spacer(1, 20))

# Tips
story.append(Paragraph("Tips", styles['Heading1']))
story.append(Spacer(1, 10))
story.append(Paragraph("&bull; Start with $10 test funds first", styles['Normal']))
story.append(Paragraph("&bull; Monitor the first few trades manually", styles['Normal']))
story.append(Paragraph("&bull; Check Gate.io for API rate limits", styles['Normal']))
story.append(Paragraph("&bull; Keep your API credentials secure", styles['Normal']))

# Build PDF
doc.build(story)
print("PDF created: /home/node/a0/workspace/c2a978d1-e9c7-41cb-931a-3360100007ca-workspace/output/gate_io_api_guide.pdf")
