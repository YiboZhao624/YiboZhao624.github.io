---
permalink: /
title: ""
excerpt: ""
author_profile: true
redirect_from: 
  - /about/
  - /about.html
---

{% if site.google_scholar_stats_use_cdn %}
{% assign gsDataBaseUrl = "https://cdn.jsdelivr.net/gh/" | append: site.repository | append: "@" %}
{% else %}
{% assign gsDataBaseUrl = "https://raw.githubusercontent.com/" | append: site.repository | append: "/" %}
{% endif %}
{% assign url = gsDataBaseUrl | append: "google-scholar-stats/gs_data_shieldsio.json" %}

<span class='anchor' id='about-me'></span>

<aside class="phd-banner" aria-label="Ph.D. opportunities">
  <strong class="phd-banner__title"><span aria-hidden="true">🎓</span> Seeking Ph.D. opportunities for Fall 2027</strong>
  <p>I’d love to connect with prospective advisors whose research aligns with mine. <span class="phd-banner__links"><a href="mailto:{{ site.author.email }}">Email</a> <span aria-hidden="true">·</span> <a href="{{ '/cv/' | relative_url }}" target="_self">CV</a></span></p>
</aside>

I am a third-year master’s student at the School of Data Science and Engineering, East China Normal University, advised by [Prof. Xiang Li](https://lixiang3776.github.io/) in the PLANING (graPh mining and LANguage processING) lab.

My research interests lie in **LLM post-training and language agents**.

**What makes information and feedback useful, and how can agents leverage them for continual improvement?**

- **Information acquisition.** How can we [retrieve relevant evidence](https://arxiv.org/abs/2505.24226) from large document collections while keeping indexing and search costs low?
- **Agent learning.** How much does search performance depend on [the training environment and reward signal](https://arxiv.org/abs/2605.27881), and how much on [the division of labor among agents](https://arxiv.org/abs/2607.07548)?
- **Learning from experience.** Which details from past interactions are [worth recalling](https://arxiv.org/abs/2607.22690), and which signals from a teacher are [worth distilling](https://arxiv.org/abs/2609.29142)?

★★★ My interests extend well beyond these topics. Whether you’re up for a quick chat or want to dive into a research project together, I’d love to hear from you!

# 🔥 News

- *2026.10* **EMNLP 2026** featured four of our papers, with [MERIT](https://aclanthology.org/2026.emnlp-main.2227/) and [MacAgentBench](https://aclanthology.org/2026.emnlp-main.2451/) in the main conference and [APEX](https://aclanthology.org/2026.findings-emnlp.2283/) and [Skill0.5](https://aclanthology.org/2026.findings-emnlp.917/) in Findings.
- *2026.10* 🌱 My work passed **100 citations** on [Google Scholar](https://scholar.google.com/citations?user=gaDH26EAAAAJ&hl=en).
- *2026.09* We released [S²D-OPD](https://arxiv.org/abs/2609.29142), a selective approach to on-policy distillation.

{% include_relative includes/pub.md %}

# 📖 Education

- *Sep 2024 – Present* · **East China Normal University** <img src="/images/logos/ecnu.png" alt="" style="width: 2.3em;"> <br>
  M.Eng. in Big Data Technology and Engineering, School of Data Science and Engineering. Expected graduation in June 2027.
- *Sep 2020 – Jun 2024* · **East China Normal University** <img src="/images/logos/ecnu.png" alt="" style="width: 2.3em;"> <br>
  Dual degree in Journalism (B.A.) and Data Science (B.Eng.), School of Communication.

# 💻 Internships

- *Dec 2025 – Sep 2026* · **Shanghai AI Laboratory**&nbsp;<img src="/images/logos/AILAB.png" alt="" style="width: 3em;"> <br>
  Research Intern in Post-Training, LLM Center, mentored by [Zichen Ding](https://heroding77.github.io/). <br>
  I led a [controlled study of search-agent training](https://arxiv.org/abs/2605.27881), contributed to [OS-Themis](https://arxiv.org/abs/2603.19191), and processed GUI data for [Intern-S2-Preview](https://arxiv.org/abs/2608.13505).

# 🏆 Honors & Awards

- *2025–2026* · National Scholarship (Graduate Students)
- *2024–2025* · Bold Exploration Corporate Scholarship

# 📚 Teaching
{: #teaching}

- *Fall 2026 and Fall 2025* · Teaching Assistant, **Contemporary Artificial Intelligence** (undergraduate), East China Normal University.

# 🔍 Service
{: #service}

- **Reviewer** · ICLR 2027, WWW 2027, KDD 2027 (Cycle 1), COLM 2026, ACL Rolling Review (ARR).

# 🎲 Fun Facts

<div id="fun-fact-container" style="position: relative; background: linear-gradient(135deg, #f5f7fa 0%, #c3cfe2 100%); border-radius: 12px; padding: 24px 28px; margin: 16px 0; min-height: 80px; display: flex; align-items: center; transition: all 0.3s ease;">
  <span id="fun-fact-text" style="font-size: 1.05em; line-height: 1.6; flex: 1; padding-right: 40px;"></span>
  <button onclick="showRandomFact()" title="Show another fact" style="position: absolute; top: 12px; right: 12px; background: none; border: none; cursor: pointer; font-size: 1.4em; opacity: 0.6; transition: opacity 0.2s, transform 0.3s; padding: 4px 8px;" onmouseover="this.style.opacity='1'; this.style.transform='rotate(180deg)'" onmouseout="this.style.opacity='0.6'; this.style.transform='rotate(0deg)'">🔄</button>
</div>

<script>
const funFacts = [
  "🚲 At 3 a.m. on January 1, 2021, I hopped on a shared bike in Wujiaochang and rode all the way back to ECNU’s Minhang campus. It took me about four hours.",
  "🎤 I'm a Hip-hop fan. My favourite rappers are Kendrick Lamar, Mac Ova Seas, and Asen.",
  "🏀 I'm an NBA fan. Let's go Blazers!",
  "🗣️ I'm a Chinese debater, and used to be the leader of the ECNU School of Communication Debate Team.",
  "💭 I like to talk about society and philosophy. My belief is partly constructed by Foucault and Camus — I think we don't know the meaning of doing something before doing it, but the meaning is created when we are doing it.",
  "📜 I love both traditional and contemporary Chinese poetry. I'd love to talk about Su Shi, Du Fu, Yu Guangzhong, and Yu Xiuhua.",
  "📚 I'm a fiction lover, including serious literature and web literature."
];
let lastFactIndex = -1;
function showRandomFact() {
  let idx;
  do { idx = Math.floor(Math.random() * funFacts.length); } while (idx === lastFactIndex && funFacts.length > 1);
  lastFactIndex = idx;
  const el = document.getElementById('fun-fact-text');
  el.style.opacity = '0';
  setTimeout(() => { el.textContent = funFacts[idx]; el.style.opacity = '1'; }, 200);
}
document.addEventListener('DOMContentLoaded', showRandomFact);
// Fallback in case DOMContentLoaded already fired
if (document.readyState !== 'loading') showRandomFact();
</script>

<p lang="la" style="margin: 2.5rem 0 0; text-align: right; color: #999999; font-family: Georgia, 'Times New Roman', serif; font-size: 1em; font-style: italic; letter-spacing: 0.04em;">Amor fati.</p>
