// static/js/resume.js
(function () {
    "use strict";

    // ============ Utility Functions ============= //
    function getCSRFToken() {
        const tokenInput = document.querySelector('input[name="csrfmiddlewaretoken"]') ||
                           document.querySelector('[name=csrfmiddlewaretoken]');
        if (tokenInput && tokenInput.value) {
            return tokenInput.value;
        }
        const metaTag = document.querySelector('meta[name="csrf-token"]');
        if (metaTag && metaTag.content) {
            return metaTag.content;
        }
        const cookie = document.cookie.split(';').find(c => c.trim().startsWith('csrftoken='));
        return cookie ? decodeURIComponent(cookie.split('=')[1]) : '';
    }
    function isValidEmail(email) {
        return /^[a-zA-Z0-9._-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,6}$/.test(email);
    }
    function isValidPhoneNumber(phone) {
        return /^[+]?[0-9\s()-]{8,20}$/.test(phone);
    }
    function isValidUrl(string) {
        try { new URL(string); return true; } catch (_) { return false; }
    }
    function isValidLinkedInUrl(url) {
        if (!/^https?:\/\//.test(url)) url = 'https://' + url;
        if (!isValidUrl(url)) return false;
        return /^https:\/\/(www\.)?linkedin\.com\//.test(url);
    }
    function isValidGitHubUrl(url) {
        if (!/^https?:\/\//.test(url)) url = 'https://' + url;
        if (!isValidUrl(url)) return false;
        return /^https:\/\/(www\.)?github\.com\/[A-Za-z0-9_.-]+\/?$/.test(url);
    }
   function isValidDOB18Plus(dateString) {

    // Format check dd-mm-yyyy
    if (!/^\d{2}-\d{2}-\d{4}$/.test(dateString)) return false;

    const [d, m, y] = dateString.split('-').map(Number);
    const dob = new Date(y, m - 1, d);
    if (isNaN(dob.getTime())) return false;

    const today = new Date();

    let age = today.getFullYear() - dob.getFullYear();
    const monthDiff = today.getMonth() - dob.getMonth();

    if (
        monthDiff < 0 ||
        (monthDiff === 0 && today.getDate() < dob.getDate())
    ) {
        age--;
    }

    return age >= 18;
}

    function clearContainer(container) {
        while (container.firstChild) container.removeChild(container.firstChild);
    }

    // =========== Dynamic Entry Functions =========== //
    function addEntry(containerId, html) {
        const container = document.getElementById(containerId);
        if (!container) return null;
        const div = document.createElement('div');
        div.className = 'entry-item';
        div.innerHTML = html;
        container.appendChild(div);

        // Remove button: only after DOM insertion!
        const btn = div.querySelector('.remove-btn');
        if (btn) {
            btn.addEventListener('click', function () {
                div.remove();
            });
        }
        return div;
    }

    // ========== Add/Remove Dynamic Sections ========== //
    function addPersonalSkill(initialValue) {
        const div = addEntry('personal-skills-container',
            `<input type="text" class="personal-skill" maxlength="50" placeholder="Personal Attribute" />
            <button type="button" class="remove-btn">Remove</button>`);
        if (div && typeof initialValue === 'string') {
            div.querySelector('.personal-skill').value = initialValue;
        }
    }
    function addTechnicalSkill(initialValue) {
        const div = addEntry('technical-skills-container',
            `<input type="text" class="technical-skill" maxlength="50" placeholder="Technical Skill" />
            <button type="button" class="remove-btn">Remove</button>`);
        if (div && typeof initialValue === 'string') {
            div.querySelector('.technical-skill').value = initialValue;
        }
    }
    function addExperience(item) {
        const div = addEntry('experience-container',
            `<input type="text" class="job-title" maxlength="60" placeholder="Job Title" />
            <input type="text" class="job-date" maxlength="30" placeholder="Date Range" />
            <input type="text" class="company" maxlength="60" placeholder="Company" />
            <textarea class="description" rows="3" maxlength="200" placeholder="Description (one per line)"></textarea>
            <button type="button" class="remove-btn">Remove</button>`);
        if (div && item && typeof item === 'object' && !(item instanceof Event)) {
            div.querySelector('.job-title').value = item.title || '';
            div.querySelector('.job-date').value = item.date || '';
            div.querySelector('.company').value = item.company || '';
            div.querySelector('.description').value = Array.isArray(item.description)
                ? item.description.join('\n')
                : (item.description || '');
        }
    }
    function addEducation(item) {
        const div = addEntry('education-container',
            `<input type="text" class="degree" maxlength="60" placeholder="Degree" />
            <input type="text" class="field" maxlength="60" placeholder="Field of Study" />
            <input type="text" class="university" maxlength="60" placeholder="University" />
            <input type="text" class="year" maxlength="10" placeholder="Year" />
            <input type="text" class="gpa" maxlength="15" placeholder="GPA/Percentage" />
            <button type="button" class="remove-btn">Remove</button>`);
        if (div && item && typeof item === 'object' && !(item instanceof Event)) {
            div.querySelector('.degree').value = item.degree || '';
            div.querySelector('.field').value = item.field || '';
            div.querySelector('.university').value = item.university || '';
            div.querySelector('.year').value = item.year || '';
            div.querySelector('.gpa').value = item.gpa || '';
        }
    }
    function addInternship(item) {
        const div = addEntry('internship-container',
            `<input type="text" class="internship-name" maxlength="60" placeholder="Organization" />
            <input type="text" class="internship-date" maxlength="30" placeholder="Date Range" />
            <input type="text" class="internship-role" maxlength="40" placeholder="Role" />
            <textarea class="internship-description" rows="3" maxlength="200" placeholder="Description (one per line)"></textarea>
            <button type="button" class="remove-btn">Remove</button>`);
        if (div && item && typeof item === 'object' && !(item instanceof Event)) {
            div.querySelector('.internship-name').value = item.org || '';
            div.querySelector('.internship-date').value = item.date || '';
            div.querySelector('.internship-role').value = item.role || '';
            div.querySelector('.internship-description').value = Array.isArray(item.desc)
                ? item.desc.join('\n')
                : (item.desc || '');
        }
    }
    function addProject(item) {
        const div = addEntry('project-container',
            `<input type="text" class="project-name" maxlength="60" placeholder="Project Name" />
            <input type="text" class="project-tech" maxlength="80" placeholder="Technologies Used" />
            <textarea class="project-description" rows="2" maxlength="200" placeholder="Brief Project Description"></textarea>
            <textarea class="project-roles" rows="3" maxlength="200" placeholder="Roles & Responsibilities (one per line)"></textarea>
            <input type="text" class="project-team" maxlength="20" placeholder="Team Size" />
            <button type="button" class="remove-btn">Remove</button>`);
        if (div && item && typeof item === 'object' && !(item instanceof Event)) {
            div.querySelector('.project-name').value = item.name || '';
            div.querySelector('.project-tech').value = item.tech || '';
            div.querySelector('.project-description').value = item.desc || '';
            div.querySelector('.project-roles').value = Array.isArray(item.roles)
                ? item.roles.join('\n')
                : (item.roles || '');
            div.querySelector('.project-team').value = item.team || '';
        }
    }

    // ============= Resume Generation Logic (ATS-Friendly) ============= //
    function escapeHtml(str) {
        return String(str || '')
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;')
            .replace(/'/g, '&#39;');
    }

    let savedResumesState = [];
    let selectedResumeId = '';
    let showStepFn = function () {};

    function getSelectedResumeId() {
        if (selectedResumeId) return selectedResumeId;
        const form = document.getElementById('resume-form');
        return (form?.dataset?.selectedResumeId || '').trim();
    }

    function setSelectedResumeId(id) {
        selectedResumeId = (id || '').trim();
        const form = document.getElementById('resume-form');
        if (form) form.dataset.selectedResumeId = selectedResumeId;
    }

    function gatherResumePayload() {
        const getVal = id => (document.getElementById(id)?.value || '').trim();
        const isChecked = id => Boolean(document.getElementById(id)?.checked);
        const gatherInputs = (containerId, inputClass) =>
            Array.from(document.querySelectorAll(`#${containerId} .${inputClass}`))
                .map(input => (input.value || '').trim())
                .filter(Boolean);

        return {
            resume_id: getSelectedResumeId(),
            resume_title: getVal('resume-title'),
            full_name: getVal('full-name'),
            email: getVal('email'),
            phone: getVal('phone'),
            dob: getVal('dob'),
            gender: getVal('gender'),
            father_name: getVal('father-name'),
            linkedin: getVal('linkedin'),
            github: getVal('github'),
            languages: getVal('languages'),
            address: getVal('address'),
            objective: getVal('objective'),
            certifications: getVal('certifications'),
            declaration: getVal('declaration'),
            include_personal_details: isChecked('include-personal-details'),
            include_declaration: isChecked('include-declaration'),
            personal_skills: gatherInputs('personal-skills-container', 'personal-skill'),
            technical_skills: gatherInputs('technical-skills-container', 'technical-skill'),
            experience: Array.from(document.querySelectorAll('#experience-container .entry-item')).map(div => ({
                title: (div.querySelector('.job-title')?.value || '').trim(),
                date: (div.querySelector('.job-date')?.value || '').trim(),
                company: (div.querySelector('.company')?.value || '').trim(),
                description: (div.querySelector('.description')?.value || '').split('\n').map(s => s.trim()).filter(Boolean)
            })).filter(e => e.title || e.company || e.description.length),
            education: Array.from(document.querySelectorAll('#education-container .entry-item')).map(div => ({
                degree: (div.querySelector('.degree')?.value || '').trim(),
                field: (div.querySelector('.field')?.value || '').trim(),
                university: (div.querySelector('.university')?.value || '').trim(),
                year: (div.querySelector('.year')?.value || '').trim(),
                gpa: (div.querySelector('.gpa')?.value || '').trim()
            })).filter(e => e.degree || e.university || e.field),
            internships: Array.from(document.querySelectorAll('#internship-container .entry-item')).map(div => ({
                org: (div.querySelector('.internship-name')?.value || '').trim(),
                date: (div.querySelector('.internship-date')?.value || '').trim(),
                role: (div.querySelector('.internship-role')?.value || '').trim(),
                desc: (div.querySelector('.internship-description')?.value || '').split('\n').map(s => s.trim()).filter(Boolean)
            })).filter(e => e.org || e.role || e.desc.length),
            projects: Array.from(document.querySelectorAll('#project-container .entry-item')).map(div => ({
                name: (div.querySelector('.project-name')?.value || '').trim(),
                tech: (div.querySelector('.project-tech')?.value || '').trim(),
                desc: (div.querySelector('.project-description')?.value || '').trim(),
                roles: (div.querySelector('.project-roles')?.value || '').split('\n').map(s => s.trim()).filter(Boolean),
                team: (div.querySelector('.project-team')?.value || '').trim()
            })).filter(e => e.name || e.desc || e.tech || e.roles.length)
        };
    }

    function validateResumeData(data) {
        if (!data.full_name || !data.email) {
            alert("Please fill in your Full Name and Email Address.");
            return false;
        }
        if (!isValidEmail(data.email)) {
            alert("Invalid email address.");
            return false;
        }
        if (data.phone && !isValidPhoneNumber(data.phone)) {
            alert("Invalid phone number.");
            return false;
        }
        if (data.linkedin && !isValidLinkedInUrl(data.linkedin)) {
            alert("Invalid LinkedIn URL.");
            return false;
        }
        if (data.github && !isValidGitHubUrl(data.github)) {
            alert("Invalid GitHub URL.");
            return false;
        }
        if (data.dob && !isValidDOB18Plus(data.dob)) {
            alert("You must be at least 18 years old.");
            return false;
        }
        return true;
    }

    function appendAtsSection(parent, title) {
        const sec = document.createElement('div');
        sec.className = "section";
        sec.innerHTML = `<div class="section-title">${escapeHtml(title)}</div>`;
        parent.appendChild(sec);
        return sec;
    }

    const DEFAULT_DECLARATION =
        "I hereby declare that the information furnished above is true, complete, and correct to the best of my knowledge and belief.";

    function populateResumeForm(data) {
        if (!data || typeof data !== 'object' || Object.keys(data).length === 0) return false;

        const setVal = (id, val) => {
            const el = document.getElementById(id);
            if (el) el.value = val || '';
        };
        setVal('resume-title', data.resume_title);
        setVal('full-name', data.full_name);
        setVal('email', data.email);
        setVal('phone', data.phone);
        setVal('gender', data.gender);
        setVal('father-name', data.father_name);
        setVal('linkedin', data.linkedin);
        setVal('github', data.github);
        setVal('languages', data.languages);
        setVal('address', data.address);
        setVal('objective', data.objective);
        setVal('certifications', data.certifications);
        setVal('declaration', data.declaration || DEFAULT_DECLARATION);

        const dobEl = document.getElementById('dob');
        if (dobEl) {
            if (dobEl._flatpickr) {
                if (data.dob) {
                    dobEl._flatpickr.setDate(data.dob, false, "d-m-Y");
                } else {
                    dobEl._flatpickr.clear();
                }
            } else {
                dobEl.value = data.dob || '';
            }
        }

        const persCheck = document.getElementById('include-personal-details');
        if (persCheck) persCheck.checked = Boolean(data.include_personal_details);
        const declCheck = document.getElementById('include-declaration');
        if (declCheck) declCheck.checked = Boolean(data.include_declaration);

        [
            'personal-skills-container',
            'technical-skills-container',
            'experience-container',
            'education-container',
            'internship-container',
            'project-container'
        ].forEach(id => {
            const c = document.getElementById(id);
            if (c) clearContainer(c);
        });

        (Array.isArray(data.personal_skills) ? data.personal_skills : []).forEach(addPersonalSkill);
        (Array.isArray(data.technical_skills) ? data.technical_skills : []).forEach(addTechnicalSkill);
        (Array.isArray(data.experience) ? data.experience : []).forEach(addExperience);
        (Array.isArray(data.internships) ? data.internships : []).forEach(addInternship);
        (Array.isArray(data.projects) ? data.projects : []).forEach(addProject);

        const eduList = Array.isArray(data.education) ? data.education : [];
        if (eduList.length) {
            eduList.forEach(addEducation);
        } else {
            addEducation();
        }
        return true;
    }

    function saveDraftSilently(data) {
        const form = document.getElementById('resume-form');
        const draftUrl = form?.dataset?.saveDraftUrl;
        if (!draftUrl) return;
        fetch(draftUrl, {
            method: 'POST',
            credentials: 'include',
            keepalive: true,
            headers: {
                'Content-Type': 'application/json',
                ...(getCSRFToken() ? { 'X-CSRFToken': getCSRFToken() } : {})
            },
            body: JSON.stringify(data)
        }).catch(() => {});
    }

    function generateResume() {
        const data = gatherResumePayload();
        if (!validateResumeData(data)) return false;
        saveDraftSilently(data);

        const out = document.getElementById('resume-output');
        clearContainer(out);

        // -- Name and Contact Header (Single-column ATS format) --
        const nameSec = document.createElement('div');
        nameSec.className = "name-section ats-header";
        const contactParts = [];
        if (data.email) contactParts.push(`<span>${escapeHtml(data.email)}</span>`);
        if (data.phone) contactParts.push(`<span>${escapeHtml(data.phone)}</span>`);
        if (data.address) contactParts.push(`<span>${escapeHtml(data.address)}</span>`);
        if (data.linkedin) contactParts.push(`<a href="${encodeURI(data.linkedin)}" target="_blank" rel="noopener">${escapeHtml(data.linkedin)}</a>`);
        if (data.github) contactParts.push(`<a href="${encodeURI(data.github)}" target="_blank" rel="noopener">${escapeHtml(data.github)}</a>`);

        nameSec.innerHTML = `
            <div class="name">${escapeHtml(data.full_name)}</div>
            <div class="contact-info">${contactParts.join(' | ')}</div>
        `;
        out.appendChild(nameSec);

        // -- Professional Summary --
        if (data.objective) {
            const sec = appendAtsSection(out, 'Professional Summary');
            const p = document.createElement('p');
            p.className = 'ats-body';
            p.textContent = data.objective;
            sec.appendChild(p);
        }

        // -- Skills (Grouped single-column ATS lines) --
        if (data.technical_skills.length || data.personal_skills.length || data.languages) {
            const sec = appendAtsSection(out, 'Skills');
            if (data.technical_skills.length) {
                const row = document.createElement('div');
                row.className = 'ats-body';
                row.innerHTML = `<strong>Technical Skills:</strong> ${escapeHtml(data.technical_skills.join(', '))}`;
                sec.appendChild(row);
            }
            if (data.personal_skills.length) {
                const row = document.createElement('div');
                row.className = 'ats-body';
                row.innerHTML = `<strong>Core Competencies:</strong> ${escapeHtml(data.personal_skills.join(', '))}`;
                sec.appendChild(row);
            }
            if (data.languages) {
                const row = document.createElement('div');
                row.className = 'ats-body';
                row.innerHTML = `<strong>Languages:</strong> ${escapeHtml(data.languages)}`;
                sec.appendChild(row);
            }
        }

        // -- Work Experience --
        if (data.experience.length) {
            const sec = appendAtsSection(out, 'Work Experience');
            data.experience.forEach(e => {
                const jobDiv = document.createElement('div');
                jobDiv.className = "job-item ats-item";
                const heading = [e.title, e.company].filter(Boolean).join(' — ');
                jobDiv.innerHTML = `<div class="job-header">
                        <span class="job-title">${escapeHtml(heading)}</span>
                        <span class="job-date">${escapeHtml(e.date)}</span>
                    </div>`;
                if (e.description.length) {
                    const ul = document.createElement('ul');
                    e.description.forEach(line => {
                        const li = document.createElement('li');
                        li.textContent = line;
                        ul.appendChild(li);
                    });
                    jobDiv.appendChild(ul);
                }
                sec.appendChild(jobDiv);
            });
        }

        // -- Internships --
        if (data.internships.length) {
            const sec = appendAtsSection(out, 'Internships');
            data.internships.forEach(e => {
                const intDiv = document.createElement('div');
                intDiv.className = "internship-item ats-item";
                const heading = [e.role, e.org].filter(Boolean).join(' — ');
                intDiv.innerHTML = `<div class="job-header">
                        <span class="job-title">${escapeHtml(heading)}</span>
                        <span class="job-date">${escapeHtml(e.date)}</span>
                    </div>`;
                if (e.desc.length) {
                    const ul = document.createElement('ul');
                    e.desc.forEach(line => {
                        const li = document.createElement('li');
                        li.textContent = line;
                        ul.appendChild(li);
                    });
                    intDiv.appendChild(ul);
                }
                sec.appendChild(intDiv);
            });
        }

        // -- Projects (Single-column linear layout, no CSS grid) --
        if (data.projects.length) {
            const sec = appendAtsSection(out, 'Projects');
            data.projects.forEach(p => {
                const pDiv = document.createElement('div');
                pDiv.className = "ats-item";
                const meta = p.tech ? ` <span class="ats-item-meta">| ${escapeHtml(p.tech)}</span>` : '';
                pDiv.innerHTML = `<div class="ats-item-title">${escapeHtml(p.name)}${meta}</div>`;
                if (p.desc) {
                    const descEl = document.createElement('div');
                    descEl.className = 'ats-body';
                    descEl.textContent = p.desc;
                    pDiv.appendChild(descEl);
                }
                const bullets = [...p.roles];
                if (p.team) bullets.push(`Team Size: ${p.team}`);
                if (bullets.length) {
                    const ul = document.createElement('ul');
                    bullets.forEach(b => {
                        const li = document.createElement('li');
                        li.textContent = b;
                        ul.appendChild(li);
                    });
                    pDiv.appendChild(ul);
                }
                sec.appendChild(pDiv);
            });
        }

        // -- Education --
        if (data.education.length) {
            const sec = appendAtsSection(out, 'Education');
            data.education.forEach(e => {
                const edDiv = document.createElement('div');
                edDiv.className = "ats-item";
                const deg = [e.degree, e.field].filter(Boolean).join(' in ');
                edDiv.innerHTML = `<div class="job-header">
                        <span class="job-title">${escapeHtml(deg || e.university)}</span>
                        <span class="job-date">${escapeHtml(e.year)}</span>
                    </div>
                    <div class="ats-body">${escapeHtml([e.university, e.gpa ? 'GPA / Percentage: ' + e.gpa : ''].filter(Boolean).join(' | '))}</div>`;
                sec.appendChild(edDiv);
            });
        }

        // -- Certifications --
        if (data.certifications) {
            const sec = appendAtsSection(out, 'Certifications');
            const certs = data.certifications.split(/\r?\n/).map(s => s.trim()).filter(Boolean);
            const ul = document.createElement('ul');
            certs.forEach(c => {
                const li = document.createElement('li');
                li.textContent = c;
                ul.appendChild(li);
            });
            sec.appendChild(ul);
        }

        // -- Optional Additional / Personal Details --
        if (data.include_personal_details) {
            const personalDetails = [
                ['Date of Birth', data.dob],
                ['Gender', data.gender],
                ["Father's Name", data.father_name]
            ].filter(([, val]) => val);
            if (personalDetails.length) {
                const sec = appendAtsSection(out, 'Additional Information');
                personalDetails.forEach(([lbl, val]) => {
                    const row = document.createElement('div');
                    row.className = 'ats-body';
                    row.innerHTML = `<strong>${escapeHtml(lbl)}:</strong> ${escapeHtml(val)}`;
                    sec.appendChild(row);
                });
            }
        }

        // -- Optional Declaration --
        if (data.include_declaration && data.declaration) {
            const decl = document.createElement('div');
            decl.className = "declaration";
            decl.innerHTML = `<div class="section-title">Declaration</div>
                <div class="declaration-text">${escapeHtml(data.declaration)}</div>`;
            out.appendChild(decl);
        }

        // Show/hide builder & resume
        document.getElementById('builder-view').style.display = 'none';
        document.getElementById('resume-view').style.display = 'block';
        document.getElementById('toggle-btn').style.display = 'block';
        window.scrollTo(0, 0);
        return true;
    }

    // ============= Saved Resumes Selector & Download ============= //
    function updateEditingBanner(title, fileUrl) {
        const banner = document.getElementById('existing-resume-banner');
        const statusEl = document.getElementById('editing-resume-status');
        const viewPdfLink = document.getElementById('view-existing-pdf-link');
        const downloadBtn = document.getElementById('download-resume');
        if (banner) banner.style.display = 'flex';
        if (statusEl && title) {
            statusEl.innerHTML = `<strong>Editing "${escapeHtml(title)}":</strong> Update any section below and click <strong>Update &amp; Download ATS PDF</strong> to save changes.`;
        }
        if (viewPdfLink) {
            if (fileUrl) {
                viewPdfLink.href = fileUrl;
                viewPdfLink.style.display = 'inline-flex';
            } else {
                viewPdfLink.style.display = 'none';
            }
        }
        if (downloadBtn) {
            downloadBtn.innerHTML = getSelectedResumeId()
                ? '<i class="fas fa-file-pdf"></i> Update &amp; Download ATS PDF'
                : '<i class="fas fa-file-pdf"></i> Download ATS PDF';
        }
    }

    function clearBuilderFields() {
        const form = document.getElementById('resume-form');
        if (form) form.reset();
        const dobEl = document.getElementById('dob');
        if (dobEl && dobEl._flatpickr) dobEl._flatpickr.clear();
        [
            'personal-skills-container',
            'technical-skills-container',
            'experience-container',
            'education-container',
            'internship-container',
            'project-container'
        ].forEach(id => {
            const c = document.getElementById(id);
            if (c) clearContainer(c);
        });
        addEducation();
        const declEl = document.getElementById('declaration');
        if (declEl) declEl.value = DEFAULT_DECLARATION;
    }

    function loadResumeIntoEditor(resumeObj) {
        if (!resumeObj) return;
        setSelectedResumeId(resumeObj.id);
        const data = resumeObj.resume_data && typeof resumeObj.resume_data === 'object'
            ? { ...resumeObj.resume_data, resume_title: resumeObj.resume_data.resume_title || resumeObj.title }
            : { resume_title: resumeObj.title };
        if (!populateResumeForm(data)) {
            clearBuilderFields();
            const titleInput = document.getElementById('resume-title');
            if (titleInput) titleInput.value = resumeObj.title || '';
        }
        updateEditingBanner(resumeObj.title, resumeObj.file_url);
        renderSavedResumesList();
        showStepFn(1);
    }

    function handleSelectSavedResume(resumeId) {
        fetch(`/student/resumes/${encodeURIComponent(resumeId)}/select/`, {
            method: 'POST',
            credentials: 'include',
            headers: getCSRFToken() ? { 'X-CSRFToken': getCSRFToken() } : {}
        })
            .then(res => {
                if (!res.ok) throw new Error(`HTTP ${res.status}`);
                return res.json();
            })
            .then(payload => {
                if (payload.status === 'success' && payload.resume) {
                    savedResumesState = savedResumesState.map(item =>
                        item.id === payload.resume.id
                            ? payload.resume
                            : { ...item, is_primary: false }
                    );
                    loadResumeIntoEditor(payload.resume);
                }
            })
            .catch(() => {
                const localItem = savedResumesState.find(item => item.id === resumeId);
                if (localItem) loadResumeIntoEditor(localItem);
            });
    }

    function handleDeleteSavedResume(resumeId) {
        if (!confirm("Delete this saved resume?")) return;
        fetch(`/student/resumes/${encodeURIComponent(resumeId)}/delete/`, {
            method: 'POST',
            credentials: 'include',
            headers: getCSRFToken() ? { 'X-CSRFToken': getCSRFToken() } : {}
        })
            .then(res => {
                if (!res.ok) throw new Error(`HTTP ${res.status}`);
                return res.json();
            })
            .then(payload => {
                if (payload.status === 'success') {
                    savedResumesState = Array.isArray(payload.resumes) ? payload.resumes : [];
                    if (getSelectedResumeId() === resumeId) {
                        const nextActive = savedResumesState.find(r => r.id === payload.active_resume_id) || savedResumesState[0];
                        if (nextActive) {
                            loadResumeIntoEditor(nextActive);
                        } else {
                            setSelectedResumeId('');
                            clearBuilderFields();
                            const banner = document.getElementById('existing-resume-banner');
                            if (banner) banner.style.display = 'none';
                            const downloadBtn = document.getElementById('download-resume');
                            if (downloadBtn) downloadBtn.innerHTML = '<i class="fas fa-file-pdf"></i> Download ATS PDF';
                        }
                    }
                    renderSavedResumesList();
                }
            })
            .catch(() => alert('Failed to delete saved resume.'));
    }

    function renderSavedResumesList() {
        const card = document.getElementById('saved-resumes-card');
        const listEl = document.getElementById('saved-resumes-list');
        if (!card || !listEl) return;
        if (!savedResumesState.length) {
            card.style.display = 'none';
            clearContainer(listEl);
            return;
        }
        card.style.display = 'block';
        clearContainer(listEl);
        const activeEditId = getSelectedResumeId();

        savedResumesState.forEach(item => {
            const isSelected = item.id === activeEditId;
            const row = document.createElement('div');
            row.className = `saved-resume-item${isSelected ? ' is-selected' : ''}`;

            const badges = [];
            if (item.is_primary) badges.push('<span class="saved-resume-badge">Active</span>');
            if (isSelected) badges.push('<span class="saved-resume-badge editing">Editing</span>');

            const subParts = [item.file_name, item.updated_at ? `Updated ${item.updated_at}` : ''].filter(Boolean);
            row.innerHTML = `
                <div class="saved-resume-meta">
                    <div class="saved-resume-name">${escapeHtml(item.title || 'ATS Resume')} ${badges.join(' ')}</div>
                    <div class="saved-resume-sub">${escapeHtml(subParts.join(' • ') || 'Saved draft')}</div>
                </div>
                <div class="saved-resume-actions">
                    <button type="button" class="saved-resume-btn edit-btn">
                        <i class="fas fa-edit"></i> ${isSelected ? 'Editing Details' : 'Select & Edit'}
                    </button>
                    ${item.file_url ? `<a href="${encodeURI(item.file_url)}" target="_blank" rel="noopener" class="saved-resume-btn"><i class="fas fa-file-pdf"></i> View PDF</a>` : ''}
                    <button type="button" class="saved-resume-btn delete-btn">
                        <i class="fas fa-trash"></i> Delete
                    </button>
                </div>
            `;
            row.querySelector('.edit-btn').addEventListener('click', () => handleSelectSavedResume(item.id));
            row.querySelector('.delete-btn').addEventListener('click', () => handleDeleteSavedResume(item.id));
            listEl.appendChild(row);
        });
    }

    function refreshSavedResumesList() {
        const form = document.getElementById('resume-form');
        const listUrl = form?.dataset?.listResumesUrl;
        if (!listUrl) return;
        fetch(listUrl, { credentials: 'include' })
            .then(res => (res.ok ? res.json() : null))
            .then(payload => {
                if (payload && Array.isArray(payload.resumes)) {
                    savedResumesState = payload.resumes;
                    renderSavedResumesList();
                }
            })
            .catch(() => {});
    }

    function downloadResume() {
        const data = gatherResumePayload();
        if (!validateResumeData(data)) return;
        generateResume();

        const form = document.getElementById('resume-form');
        const endpoint = form?.dataset?.generateAtsUrl || '/student/generate_ats_resume/';
        const safeName = (data.full_name || 'resume').replace(/\s+/g, '_');
        const fileName = `${safeName}_ATS_Resume.pdf`;
        const downloadBtn = document.getElementById('download-resume');
        const originalText = downloadBtn ? downloadBtn.textContent : '';
        if (downloadBtn) {
            downloadBtn.disabled = true;
            downloadBtn.textContent = 'Generating ATS PDF...';
        }

        fetch(endpoint, {
            method: 'POST',
            credentials: 'include',
            headers: {
                'Content-Type': 'application/json',
                ...(getCSRFToken() ? { 'X-CSRFToken': getCSRFToken() } : {})
            },
            body: JSON.stringify(data)
        })
            .then(async res => {
                if (!res.ok) {
                    const err = await res.json().catch(() => ({}));
                    throw new Error(err.message || `HTTP ${res.status}`);
                }
                const saved = res.headers.get('X-Resume-Saved') === 'true';
                const resumeId = res.headers.get('X-Resume-Id') || '';
                const resumeTitle = res.headers.get('X-Resume-Title') || '';
                const resumeUrl = res.headers.get('X-Resume-Url') || '';
                const pdfBlob = await res.blob();
                return { pdfBlob, saved, resumeId, resumeTitle, resumeUrl };
            })
            .then(({ pdfBlob, saved, resumeId, resumeTitle, resumeUrl }) => {
                const url = URL.createObjectURL(pdfBlob);
                const link = document.createElement('a');
                link.href = url;
                link.download = fileName;
                document.body.appendChild(link);
                link.click();
                link.remove();
                setTimeout(() => URL.revokeObjectURL(url), 1000);
                if (saved) {
                    if (resumeId) setSelectedResumeId(resumeId);
                    if (resumeTitle) {
                        const titleInput = document.getElementById('resume-title');
                        if (titleInput && !titleInput.value.trim()) titleInput.value = resumeTitle;
                    }
                    updateEditingBanner(resumeTitle || data.resume_title || data.full_name, resumeUrl);
                    refreshSavedResumesList();
                    alert("ATS-friendly resume PDF downloaded and saved on your profile.");
                }
            })
            .catch(err => {
                alert(err.message || 'Failed to generate ATS resume PDF.');
            })
            .finally(() => {
                if (downloadBtn) {
                    downloadBtn.disabled = false;
                    downloadBtn.innerHTML = getSelectedResumeId()
                        ? '<i class="fas fa-file-pdf"></i> Update &amp; Download ATS PDF'
                        : '<i class="fas fa-file-pdf"></i> Download ATS PDF';
                }
            });
    }

    function printResume() {
        if (!generateResume()) return;
        setTimeout(function () { window.print(); }, 100);
    }

    // ============= Toggle View ============= //
    function toggleView() {
        const builderView = document.getElementById('builder-view');
        const resumeView = document.getElementById('resume-view');
        const toggleBtn = document.getElementById('toggle-btn');
        if (builderView.style.display === 'none') {
            builderView.style.display = 'block';
            resumeView.style.display = 'none';
            toggleBtn.style.display = 'none';
        } else {
            generateResume();
        }
    }

    // ============= Initialize All ============= //
    document.addEventListener('DOMContentLoaded', function () {
        // Datepicker
   if (typeof flatpickr !== "undefined") {

    // 🎯 Calculate date exactly 18 years ago
    const today = new Date();
    const minAgeDate = new Date(
        today.getFullYear() - 18,
        today.getMonth(),
        today.getDate()
    );

    flatpickr("#dob", {
        dateFormat: "d-m-Y",
        maxDate: minAgeDate,   // OK cannot select if age < 18
        allowInput: true,
        disableMobile: true,
        monthSelectorType: "dropdown",
        yearSelectorType: "dropdown"
    });

} else {
    console.error("Flatpickr not loaded");
}



        // Pre-populate saved resumes selector and previously saved resume data if present
        const savedListScript = document.getElementById('saved-resumes-list-data');
        if (savedListScript) {
            try {
                const parsedList = JSON.parse(savedListScript.textContent || '[]');
                if (Array.isArray(parsedList)) savedResumesState = parsedList;
            } catch (_) {
                savedResumesState = [];
            }
        }
        setSelectedResumeId(document.getElementById('resume-form')?.dataset?.selectedResumeId || '');

        let populatedSaved = false;
        const savedScript = document.getElementById('saved-resume-data');
        if (savedScript) {
            try {
                const savedData = JSON.parse(savedScript.textContent || '{}');
                populatedSaved = populateResumeForm(savedData);
            } catch (_) {
                populatedSaved = false;
            }
        }
        if (!populatedSaved) {
            addEducation();
            document.getElementById('declaration').value = DEFAULT_DECLARATION;
        }
        renderSavedResumesList();

        const newResumeBtn = document.getElementById('new-resume-btn');
        if (newResumeBtn) {
            newResumeBtn.addEventListener('click', function () {
                setSelectedResumeId('');
                clearBuilderFields();
                const banner = document.getElementById('existing-resume-banner');
                if (banner) banner.style.display = 'none';
                const downloadBtn = document.getElementById('download-resume');
                if (downloadBtn) downloadBtn.innerHTML = '<i class="fas fa-file-pdf"></i> Download ATS PDF';
                renderSavedResumesList();
                showStep(1);
                document.getElementById('resume-title')?.focus();
            });
        }

        const resetBtn = document.getElementById('reset-resume-form');
        if (resetBtn) {
            resetBtn.addEventListener('click', function () {
                if (!confirm("Clear all resume fields and start a fresh form? Your existing PDF stays saved until you download a new one.")) {
                    return;
                }
                clearBuilderFields();
                showStep(1);
            });
        }

        // Add button event handlers (NO inline handlers in HTML!)
        document.getElementById('add-personal-skill').addEventListener('click', addPersonalSkill);
        document.getElementById('add-technical-skill').addEventListener('click', addTechnicalSkill);
        document.getElementById('add-experience').addEventListener('click', addExperience);
        document.getElementById('add-education').addEventListener('click', addEducation);
        document.getElementById('add-internship').addEventListener('click', addInternship);
        document.getElementById('add-project').addEventListener('click', addProject);

        // Main action buttons
        document.getElementById('generate-resume').addEventListener('click', generateResume);
        document.getElementById('download-resume').addEventListener('click', downloadResume);
        if (document.getElementById('toggle-btn'))
            document.getElementById('toggle-btn').addEventListener('click', toggleView);

        // Default view
        document.getElementById('resume-view').style.display = 'none';
        document.getElementById('toggle-btn').style.display = 'none';

        // ============= Multi-Step Wizard Logic ============= //
        let currentStep = 1;
        const totalSteps = 4;

        function showStep(stepNum) {
            stepNum = Math.max(1, Math.min(totalSteps, stepNum));

            // Show active step card, hide others
            document.querySelectorAll('.step-card').forEach(card => {
                if (parseInt(card.dataset.step) === stepNum) {
                    card.classList.add('active-step');
                } else {
                    card.classList.remove('active-step');
                }
            });

            // Update Stepper Progress Bar
            document.querySelectorAll('.step-item').forEach(item => {
                const itemStep = parseInt(item.dataset.step);
                item.classList.remove('active', 'completed');
                if (itemStep === stepNum) {
                    item.classList.add('active');
                } else if (itemStep < stepNum) {
                    item.classList.add('completed');
                }
            });

            document.querySelectorAll('.step-line').forEach((line, index) => {
                if (index + 1 < stepNum) {
                    line.classList.add('active');
                } else {
                    line.classList.remove('active');
                }
            });

            currentStep = stepNum;
            const builderView = document.getElementById('builder-view');
            if (builderView) {
                builderView.scrollIntoView({ behavior: 'smooth', block: 'start' });
            }
        }

        // Next Step Buttons
        document.querySelectorAll('.wizard-btn.btn-next').forEach(btn => {
            btn.addEventListener('click', function () {
                const nextStep = parseInt(this.dataset.next);

                // Step 1 Validation before proceeding
                if (currentStep === 1) {
                    const fullName = (document.getElementById('full-name')?.value || '').trim();
                    const email = (document.getElementById('email')?.value || '').trim();

                    if (!fullName) {
                        alert("Please enter your Full Name before proceeding.");
                        document.getElementById('full-name')?.focus();
                        return;
                    }
                    if (!email) {
                        alert("Please enter your Email Address before proceeding.");
                        document.getElementById('email')?.focus();
                        return;
                    }
                    if (!isValidEmail(email)) {
                        alert("Please enter a valid Email Address.");
                        document.getElementById('email')?.focus();
                        return;
                    }
                }

                showStep(nextStep);
            });
        });

        // Previous Step Buttons
        document.querySelectorAll('.wizard-btn.btn-prev').forEach(btn => {
            btn.addEventListener('click', function () {
                const prevStep = parseInt(this.dataset.prev);
                showStep(prevStep);
            });
        });

        // Click on Stepper items to jump to completed/earlier steps
        document.querySelectorAll('.step-item').forEach(item => {
            item.addEventListener('click', function () {
                const targetStep = parseInt(this.dataset.step);
                if (targetStep < currentStep || this.classList.contains('completed')) {
                    showStep(targetStep);
                }
            });
        });

        // Initialize Step 1
        showStepFn = showStep;
        showStep(1);
    });

    // (Optional: Expose for console debug)
    window.generateResume = generateResume;
    window.downloadResume = downloadResume;
    window.toggleView = toggleView;

})();
