// =========================================================================
// PRINCEFORM SUPER ADMIN & FOUNDER CONTROL PORTAL JS
// =========================================================================

let allAdminForms = [];

document.addEventListener("DOMContentLoaded", () => {
    checkAdminAccess();
    loadAdminStats();
    loadAdminReports();
    loadAdminForms();
    loadAdminUsers();
});

async function checkAdminAccess() {
    try {
        const res = await fetch("/api/admin/check-access");
        const data = await res.json();
        if (!data.isSuperAdmin) {
            window.location.href = "/dashboard";
        }
    } catch(err) {
        window.location.href = "/dashboard";
    }
}

function switchAdminTab(tabId, btnEl) {
    document.querySelectorAll(".tab-content").forEach(el => el.classList.remove("active"));
    document.querySelectorAll(".tab-btn").forEach(el => el.classList.remove("active"));
    
    const target = document.getElementById(tabId);
    if (target) target.classList.add("active");
    if (btnEl) btnEl.classList.add("active");
}

async function loadAdminStats() {
    try {
        const res = await fetch("/api/admin/stats");
        if (!res.ok) return;
        const data = await res.json();
        
        document.getElementById("stat-total-forms").innerText = data.totalForms || 0;
        document.getElementById("stat-total-users").innerText = data.totalUsers || 0;
        document.getElementById("stat-total-responses").innerText = data.totalResponses || 0;
        document.getElementById("stat-pending-reports").innerText = data.pendingReports || 0;
    } catch(err) {
        console.error("Error loading admin stats:", err);
    }
}

async function loadAdminReports() {
    const tbody = document.getElementById("admin-reports-table-body");
    if (!tbody) return;
    
    try {
        const res = await fetch("/api/admin/reports");
        if (!res.ok) throw new Error("Failed to fetch reports");
        const reports = await res.json();
        
        if (reports.length === 0) {
            tbody.innerHTML = `<tr><td colspan="6" style="text-align: center; padding: 24px; color: #64748b;">🛡️ Zero violation reports flagged across the platform.</td></tr>`;
            return;
        }
        
        let html = "";
        reports.forEach(r => {
            const dateStr = r.createdAt ? new Date(r.createdAt).toLocaleString() : "Recently";
            const isDisabled = r.formIsDisabled;
            
            html += `
                <tr>
                    <td><span style="background: rgba(239, 68, 68, 0.1); color: #ef4444; font-weight: 700; font-size: 0.75rem; padding: 3px 10px; border-radius: 12px;">${escapeHTML(r.reason.toUpperCase())}</span></td>
                    <td>
                        <div style="font-weight: 700;">${escapeHTML(r.formTitle)}</div>
                        <a href="/form/${r.formId}" target="_blank" style="color: #673ab7; font-size: 0.78rem; text-decoration: none;">View Public Form &rarr;</a>
                    </td>
                    <td style="max-width: 280px; word-break: break-word;">${escapeHTML(r.details || 'No additional details provided.')}</td>
                    <td style="font-size: 0.8rem; color: #64748b;">${escapeHTML(dateStr)}</td>
                    <td>
                        ${isDisabled ? '<span style="background: #ef4444; color: #fff; font-size: 0.75rem; padding: 2px 8px; border-radius: 10px; font-weight: 700;">SUSPENDED</span>' : '<span style="background: #10b981; color: #fff; font-size: 0.75rem; padding: 2px 8px; border-radius: 10px; font-weight: 700;">ACTIVE</span>'}
                    </td>
                    <td>
                        <button type="button" onclick="adminToggleDisableForm('${r.formId}')" class="action-btn ${isDisabled ? 'action-btn-success' : 'action-btn-danger'}">
                            ${isDisabled ? 'Re-enable Form' : '🚫 Suspend Form'}
                        </button>
                    </td>
                </tr>
            `;
        });
        tbody.innerHTML = html;
    } catch(err) {
        console.error(err);
        tbody.innerHTML = `<tr><td colspan="6" style="text-align: center; color: #ef4444;">Failed to load violation reports.</td></tr>`;
    }
}

async function loadAdminForms() {
    const tbody = document.getElementById("admin-forms-table-body");
    if (!tbody) return;
    
    try {
        const res = await fetch("/api/admin/forms");
        if (!res.ok) throw new Error("Failed to fetch forms");
        allAdminForms = await res.json();
        renderAdminFormsTable(allAdminForms);
    } catch(err) {
        console.error(err);
        tbody.innerHTML = `<tr><td colspan="6" style="text-align: center; color: #ef4444;">Failed to load forms directory.</td></tr>`;
    }
}

function renderAdminFormsTable(forms) {
    const tbody = document.getElementById("admin-forms-table-body");
    if (!tbody) return;
    
    if (forms.length === 0) {
        tbody.innerHTML = `<tr><td colspan="6" style="text-align: center; padding: 24px; color: #64748b;">No forms found.</td></tr>`;
        return;
    }
    
    let html = "";
    forms.forEach(f => {
        const dateStr = f.createdAt ? new Date(f.createdAt).toLocaleDateString() : "Recently";
        const isDisabled = f.isDisabled;
        
        html += `
            <tr>
                <td>
                    <div style="font-weight: 700; font-size: 0.95rem;">${escapeHTML(f.title)}</div>
                    <div style="display: flex; gap: 10px; font-size: 0.78rem; margin-top: 2px;">
                        <a href="/form/${f.id}" target="_blank" style="color: #673ab7; text-decoration: none;">🌐 Preview Form</a>
                        <a href="/edit/${f.id}" target="_blank" style="color: #3b82f6; text-decoration: none;">✏️ Open Editor</a>
                    </div>
                </td>
                <td style="font-size: 0.85rem; font-weight: 600; color: #475569;">${escapeHTML(f.ownerEmail)}</td>
                <td style="font-weight: 700; color: #1e293b;">${f.responseCount || 0}</td>
                <td style="font-size: 0.8rem; color: #64748b;">${escapeHTML(dateStr)}</td>
                <td>
                    ${isDisabled ? '<span style="background: #ef4444; color: #fff; font-size: 0.75rem; padding: 2px 8px; border-radius: 10px; font-weight: 700;">SUSPENDED</span>' : '<span style="background: #10b981; color: #fff; font-size: 0.75rem; padding: 2px 8px; border-radius: 10px; font-weight: 700;">ACTIVE</span>'}
                </td>
                <td>
                    <div style="display: flex; gap: 6px;">
                        <button type="button" onclick="adminToggleDisableForm('${f.id}')" class="action-btn ${isDisabled ? 'action-btn-success' : 'action-btn-danger'}">
                            ${isDisabled ? 'Re-enable' : '🚫 Suspend'}
                        </button>
                        <button type="button" onclick="adminDeleteForm('${f.id}')" class="action-btn action-btn-danger" title="Permanently Delete Form">
                            🗑️
                        </button>
                    </div>
                </td>
            </tr>
        `;
    });
    tbody.innerHTML = html;
}

function filterAdminForms() {
    const q = (document.getElementById("admin-forms-search").value || "").toLowerCase().trim();
    if (!q) {
        renderAdminFormsTable(allAdminForms);
        return;
    }
    const filtered = allAdminForms.filter(f => 
        (f.title || "").toLowerCase().includes(q) || 
        (f.ownerEmail || "").toLowerCase().includes(q)
    );
    renderAdminFormsTable(filtered);
}

async function adminToggleDisableForm(formId) {
    const isConfirm = confirm("Are you sure you want to change the active/suspended status of this form?");
    if (!isConfirm) return;
    
    // Instant Optimistic UI Update
    const targetFormIndex = allAdminForms.findIndex(f => f.id === formId);
    let prevState = false;
    if (targetFormIndex !== -1) {
        prevState = allAdminForms[targetFormIndex].isDisabled;
        allAdminForms[targetFormIndex].isDisabled = !prevState;
        renderAdminFormsTable(allAdminForms);
    }
    
    try {
        const res = await fetch(`/api/admin/forms/${formId}/toggle-disable`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ reason: "Disabled by PrinceForm Security & Trust Administration." })
        });
        const data = await res.json();
        if (res.ok) {
            loadAdminStats();
            loadAdminReports();
            loadAdminForms();
        } else {
            // Revert on failure
            if (targetFormIndex !== -1) {
                allAdminForms[targetFormIndex].isDisabled = prevState;
                renderAdminFormsTable(allAdminForms);
            }
            alert(data.detail || "Failed to update form status.");
        }
    } catch(err) {
        if (targetFormIndex !== -1) {
            allAdminForms[targetFormIndex].isDisabled = prevState;
            renderAdminFormsTable(allAdminForms);
        }
        alert("Failed to update form status.");
    }
}

async function adminDeleteForm(formId) {
    if (!confirm("⚠️ PERMANENT DELETION: Are you sure you want to permanently delete this form and all its response submissions?")) return;
    
    // Instant Optimistic UI Removal
    allAdminForms = allAdminForms.filter(f => f.id !== formId);
    renderAdminFormsTable(allAdminForms);
    
    try {
        const res = await fetch(`/api/admin/forms/${formId}`, { method: "DELETE" });
        const data = await res.json();
        if (res.ok) {
            loadAdminStats();
            loadAdminReports();
            loadAdminForms();
        } else {
            loadAdminForms(); // Re-sync table on error
            alert(data.detail || "Failed to delete form.");
        }
    } catch(err) {
        loadAdminForms();
        alert("Failed to delete form.");
    }
}

async function loadAdminUsers() {
    const tbody = document.getElementById("admin-users-table-body");
    if (!tbody) return;
    
    try {
        const res = await fetch("/api/admin/users");
        if (!res.ok) throw new Error("Failed to fetch users");
        const users = await res.json();
        
        if (users.length === 0) {
            tbody.innerHTML = `<tr><td colspan="6" style="text-align: center; padding: 24px; color: #64748b;">No registered user accounts found.</td></tr>`;
            return;
        }
        
        let html = "";
        users.forEach(u => {
            const dateStr = u.createdAt ? new Date(u.createdAt).toLocaleDateString() : "Recently";
            const isBanned = u.isBanned;
            const isSuperAdmin = (u.email || "").toLowerCase() === "contact.princeform@gmail.com" || (u.username || "").toLowerCase() === "princeform" || u.role === "super_admin";
            
            html += `
                <tr>
                    <td>
                        <div style="font-weight: 700; font-size: 0.95rem;">${escapeHTML(u.username)}</div>
                        <div style="font-size: 0.78rem; color: #64748b;">${escapeHTML(u.email || 'No Email')}</div>
                    </td>
                    <td>
                        ${isSuperAdmin ? '<span style="background: linear-gradient(135deg, #673ab7, #9c27b0); color: #fff; font-size: 0.75rem; font-weight: 700; padding: 2px 10px; border-radius: 12px;">👑 FOUNDER / ADMIN</span>' : '<span style="background: rgba(100,116,139,0.1); color: #64748b; font-size: 0.75rem; font-weight: 700; padding: 2px 8px; border-radius: 10px;">USER</span>'}
                    </td>
                    <td style="font-weight: 700; color: #1e293b;">${u.formCount || 0}</td>
                    <td style="font-size: 0.8rem; color: #64748b;">${escapeHTML(dateStr)}</td>
                    <td>
                        ${isBanned ? '<span style="background: #ef4444; color: #fff; font-size: 0.75rem; padding: 2px 8px; border-radius: 10px; font-weight: 700;">BANNED</span>' : '<span style="background: #10b981; color: #fff; font-size: 0.75rem; padding: 2px 8px; border-radius: 10px; font-weight: 700;">ACTIVE</span>'}
                    </td>
                    <td>
                        ${isSuperAdmin ? '<span style="font-size: 0.78rem; color: #64748b; font-style: italic;">Protected</span>' : `
                            <button type="button" onclick="adminToggleBanUser('${u.id}')" class="action-btn ${isBanned ? 'action-btn-success' : 'action-btn-danger'}">
                                ${isBanned ? 'Unban Account' : '🚫 Ban Account'}
                            </button>
                        `}
                    </td>
                </tr>
            `;
        });
        tbody.innerHTML = html;
    } catch(err) {
        console.error(err);
        tbody.innerHTML = `<tr><td colspan="6" style="text-align: center; color: #ef4444;">Failed to load user directory.</td></tr>`;
    }
}

async function adminToggleBanUser(userId) {
    if (!confirm("Are you sure you want to change the ban status of this account?")) return;
    
    try {
        const res = await fetch(`/api/admin/users/${userId}/toggle-ban`, { method: "POST" });
        const data = await res.json();
        if (res.ok) {
            alert(data.message || "Account status updated successfully.");
            loadAdminUsers();
        } else {
            alert(data.detail || "Failed to update user status.");
        }
    } catch(err) {
        alert("Failed to update user status.");
    }
}

function escapeHTML(str) {
    if (!str) return '';
    return String(str)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#039;');
}
