(function () {
  const GROUPS = [
    {
      title: "Data protection - UK GDPR",
      items: [
        {
          title: "ICO data protection fee",
          text: "Most UK organisations that use personal information must pay the ICO data protection fee unless an exemption applies. The ICO guide lists fees from £52 to £3,763, depending on size and turnover.",
          links: [{ label: "ICO fee guide", href: "https://ico.org.uk/for-organisations/data-protection-fee/data-protection-fee" }],
        },
        {
          title: "Lawful basis and legitimate interests",
          text: "You must have a valid lawful basis before you use personal information. Legitimate interests can apply only after a purpose, necessity and balancing test.",
          links: [{ label: "ICO lawful basis guide", href: "https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/lawful-basis/a-guide-to-lawful-basis" }],
        },
        {
          title: "Data protection impact assessment",
          text: "A data protection impact assessment is required before processing that is likely to result in a high risk to people. It helps you find and reduce those risks.",
          links: [{ label: "ICO DPIA guidance", href: "https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/accountability-and-governance/data-protection-impact-assessments-dpias/" }],
        },
        {
          title: "Privacy notice and the right to be informed",
          text: "People have the right to be informed about how their personal data is used. A privacy notice should give that information in clear language when the data is collected.",
          links: [{ label: "ICO right to be informed", href: "https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/individual-rights/individual-rights/right-to-be-informed/" }],
        },
        {
          title: "Objection and erasure requests",
          text: "People can object to some uses of their personal data, including an absolute right to object to direct marketing. They can also ask for erasure in the cases set out by the ICO, though that right is not absolute.",
          links: [
            { label: "ICO right to object", href: "https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/individual-rights/individual-rights/right-to-object" },
            { label: "ICO right to erasure", href: "https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/individual-rights/individual-rights/right-to-erasure" },
          ],
        },
        {
          title: "Records of processing",
          text: "Controllers and processors must keep a record of processing activities under Article 30 of the UK GDPR. Smaller organisations have a limited exemption, but still record higher-risk or regular processing.",
          links: [{ label: "ICO documentation guidance", href: "https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/accountability-and-governance/documentation/what-is-documentation/" }],
        },
        {
          title: "Breach reporting within 72 hours",
          text: "A notifiable personal data breach must be reported to the ICO without undue delay and within 72 hours of becoming aware of it. You must also keep a record of breaches.",
          links: [{ label: "ICO breach guide", href: "https://ico.org.uk/for-organisations/report-a-breach/personal-data-breach/personal-data-breaches-a-guide/" }],
        },
        {
          title: "EU representative - GDPR Article 27",
          text: "A controller or processor outside the EU that offers goods or services to people in the EU, or monitors their behaviour there, must appoint a representative in the Union under GDPR Article 27, unless an exception applies.",
          links: [{ label: "GDPR on EUR-Lex", href: "https://eur-lex.europa.eu/eli/reg/2016/679/oj/eng" }],
        },
      ],
    },
    {
      title: "Hosting and international transfers",
      items: [
        {
          title: "ICO international transfers guidance",
          text: "UK GDPR restricts sending or making personal information available to a separate organisation outside the UK. The ICO guidance explains when those rules apply and how a restricted transfer can be made.",
          links: [{ label: "ICO international transfers", href: "https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/international-transfers" }],
        },
        {
          title: "Processor contracts",
          text: "Processing by a processor must be governed by a written contract. The ICO sets out the minimum terms that contract must include.",
          links: [{ label: "ICO processor contracts", href: "https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/accountability-and-governance/contracts-and-liabilities-between-controllers-and-processors-multi/" }],
        },
        {
          title: "EU standard contractual clauses",
          text: "EU standard contractual clauses are pre-approved terms that can provide appropriate safeguards for personal data transferred from the EU to a third country.",
          links: [{ label: "European Commission SCC page", href: "https://commission.europa.eu/law/law-topic/data-protection/international-dimension-data-protection/standard-contractual-clauses-scc_en" }],
        },
      ],
    },
    {
      title: "Security and government buyers",
      items: [
        {
          title: "Cyber Essentials and Plus",
          text: "Cyber Essentials is the NCSC scheme for five basic technical controls, and Cyber Essentials Plus adds independent technical testing. PPN 014 asks in-scope public bodies to require Cyber Essentials or Cyber Essentials Plus, or equivalent controls, for certain higher-risk contracts.",
          links: [
            { label: "NCSC Cyber Essentials", href: "https://www.ncsc.gov.uk/cyberessentials/overview" },
            { label: "PPN 014 on GOV.UK", href: "https://www.gov.uk/government/publications/ppn-014-cyber-essentials-scheme" },
          ],
        },
        {
          title: "G-Cloud on the Digital Marketplace",
          text: "Public sector buyers can find cloud hosting, software and support on the Digital Marketplace from suppliers on the G-Cloud framework.",
          links: [{ label: "Digital Marketplace", href: "https://www.gov.uk/digital-marketplace" }],
        },
        {
          title: "Central Digital Platform - Procurement Act 2023",
          text: "Under the Procurement Act 2023, suppliers register on the Central Digital Platform and store core supplier information there for covered procurements.",
          links: [{ label: "Central Digital Platform guidance", href: "https://www.gov.uk/government/publications/procurement-act-2023-guidance-documents-procure-phase/guidance-central-digital-platform-and-publication-of-information-html" }],
        },
        {
          title: "NCSC penetration testing",
          text: "NCSC describes penetration testing as an authorised attempt to breach a system in order to gain assurance. It should check vulnerability management, and testers should be qualified and experienced.",
          links: [{ label: "NCSC penetration testing", href: "https://www.ncsc.gov.uk/guidance/penetration-testing" }],
        },
        {
          title: "ISO/IEC 27001",
          text: "ISO/IEC 27001 sets requirements for an information security management system. Certification is one way to show that system is in place, and it is optional.",
          links: [{ label: "ISO/IEC 27001", href: "https://www.iso.org/standard/27001" }],
        },
      ],
    },
    {
      title: "Accessibility, AI and sector rules",
      items: [
        {
          title: "WCAG 2.2 AA",
          text: "WCAG 2.2 sets testable success criteria for making web content more accessible. Level AA is the middle conformance level.",
          links: [{ label: "WCAG 2.2", href: "https://www.w3.org/TR/WCAG22/" }],
        },
        {
          title: "EU AI Act Article 50 transparency",
          text: "Article 50 of the EU AI Act requires certain AI systems to tell people they are interacting with AI, and to mark or disclose some AI-generated content.",
          links: [{ label: "AI Act on EUR-Lex", href: "https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:32024R1689" }],
        },
        {
          title: "EU DORA for insurer clients",
          text: "DORA sets digital operational resilience rules for EU financial entities, including insurance and reinsurance undertakings. Those rules cover ICT risk, incident reporting and third-party ICT providers.",
          links: [{ label: "DORA on EUR-Lex", href: "https://eur-lex.europa.eu/eli/reg/2022/2554/oj/eng" }],
        },
        {
          title: "MHRA software as a medical device",
          text: "MHRA explains when software, including AI, is regulated as a medical device and how that software is classified.",
          links: [{ label: "MHRA software and AI guidance", href: "https://www.gov.uk/government/publications/software-and-artificial-intelligence-ai-as-a-medical-device/software-and-artificial-intelligence-ai-as-a-medical-device" }],
        },
      ],
    },
    {
      title: "Payments, tax and website rules",
      items: [
        {
          title: "PCI DSS",
          text: "PCI DSS sets technical and operational requirements for organisations that store, process or transmit cardholder data, or that can affect that environment.",
          links: [{ label: "PCI DSS", href: "https://www.pcisecuritystandards.org/standards/pci-dss/" }],
        },
        {
          title: "Consumer 14-day cancellation",
          text: "For a distance or off-premises service contract, the consumer can usually cancel within 14 days of entering the contract, without giving a reason. Exceptions apply.",
          links: [{ label: "Consumer Contracts Regulations", href: "https://www.legislation.gov.uk/uksi/2013/3134/regulation/30" }],
        },
        {
          title: "UK VAT registration threshold",
          text: "A UK business must register for VAT if taxable turnover for the last 12 months goes over £90,000, or if it expects to go over that threshold in the next 30 days.",
          links: [{ label: "GOV.UK VAT registration", href: "https://www.gov.uk/register-for-vat" }],
        },
        {
          title: "EU VAT One Stop Shop",
          text: "The EU VAT One Stop Shop lets a business register once, file one return and pay VAT for covered cross-border sales to EU consumers.",
          links: [{ label: "EU VAT One Stop Shop", href: "https://europa.eu/youreurope/business/finance-and-tax/vat/one-stop-shop/index_en.htm" }],
        },
        {
          title: "Cookie consent",
          text: "The ICO says you must tell people about cookies, explain what they do, and get consent before setting cookies that are not strictly necessary.",
          links: [{ label: "ICO cookies guidance", href: "https://ico.org.uk/for-organisations/direct-marketing-and-privacy-and-electronic-communications/guide-to-pecr/cookies-and-similar-technologies/" }],
        },
      ],
    },
    {
      title: "Content and standards",
      items: [
        {
          title: "UK copyright exceptions and fair dealing",
          text: "GOV.UK explains the UK copyright exceptions, including fair dealing for non-commercial research, criticism, review and news reporting. Fair dealing depends on the facts of each use.",
          links: [{ label: "GOV.UK copyright exceptions", href: "https://www.gov.uk/guidance/exceptions-to-copyright" }],
        },
        {
          title: "X developer terms",
          text: "The X Developer Agreement governs access to the X API and X Content. Use of that material must follow the agreement and the X Developer Policy.",
          links: [{ label: "X Developer Agreement", href: "https://developer.x.com/en/developer-terms/agreement" }],
        },
        {
          title: "ISO 31000 and ISO 31030",
          text: "ISO 31000 gives principles and guidelines for managing risk. ISO 31030 gives guidance on managing travel risk for organisations and their travellers.",
          links: [
            { label: "ISO 31000", href: "https://www.iso.org/standard/31000" },
            { label: "ISO 31030", href: "https://www.iso.org/standard/54204.html" },
          ],
        },
      ],
    },
  ];

  function escapeHtml(value) {
    return String(value || "").replace(/[&<>"']/g, function (char) {
      return ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[char];
    });
  }

  function render(root) {
    if (!root || root.dataset.ready === "1") return;
    root.innerHTML =
      '<div class="phead"><h2>Compliance</h2><span class="meta">Reference list for a UK-based risk intelligence platform</span></div>' +
      '<p class="compliance-lead">These notes list requirements that can apply when running a UK-based risk intelligence platform. This list doesn\'t show whether any of them have been met.</p>' +
      GROUPS.map(function (group) {
        return '<section class="compliance-group"><h3>' + escapeHtml(group.title) + "</h3>" +
          group.items.map(function (item) {
            return '<article class="compliance-item"><h4>' + escapeHtml(item.title) + "</h4><p>" + escapeHtml(item.text) + "</p><p class=\"compliance-links\">" +
              item.links.map(function (link) {
                return '<a href="' + escapeHtml(link.href) + '" target="_blank" rel="noopener noreferrer">' + escapeHtml(link.label) + "</a>";
              }).join(" ") +
              "</p></article>";
          }).join("") +
          "</section>";
      }).join("") +
      '<p class="compliance-foot">This is general information, not legal advice.</p>' +
      '<p class="compliance-foot">Links checked - 30 December 2026</p>';
    root.dataset.ready = "1";
  }

  window.EmeraldCompliance = { render: render };
})();
