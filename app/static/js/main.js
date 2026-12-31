// Shared helpers used by page scripts (loaded on every page via base.html)

// Escape user-entered text before inserting it into HTML
function escapeHtml(value) {
    return $("<div>").text(value == null ? "" : value).html();
}

// Send a JS object as JSON (matches the request.is_json checks in Flask)
function sendJSON(method, url, data) {
    return $.ajax({
        type: method,
        url: url,
        contentType: "application/json",
        data: JSON.stringify(data),
        dataType: "json"
    });
}

function postJSON(url, data) {
    return sendJSON("POST", url, data);
}

function putJSON(url, data) {
    return sendJSON("PUT", url, data);
}

// Placeholder row for empty tables
function emptyRow(colspan, message) {
    return `<tr><td colspan="${colspan}" class="text-center text-muted">${message}</td></tr>`;
}

// Show an API error in a Bootstrap alert
function showError(target, xhr) {
    let message = "Request failed.";
    if (xhr.responseJSON && xhr.responseJSON.error) {
        message = xhr.responseJSON.error;
    } else if (xhr.status === 500) {
        message = "Server error — is the database connected?";
    }
    $(target).html(`<div class="alert alert-danger">${escapeHtml(message)}</div>`);
}
