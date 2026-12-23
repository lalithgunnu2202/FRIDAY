// chat_demo.html runs on the same page, so these names must differ from the ones in its script
const chatList = document.getElementById("chat-list");
const noChats = document.getElementById("no-chats");
const noMatches = document.getElementById("no-matches");
const chatSearch = document.getElementById("chat-search");
const chatIntro = document.getElementById("chat-intro");
const chatView = document.getElementById("chat-view");
const chatName = document.getElementById("chat-name");
const messageList = document.getElementById("message-list");
const chatProblem = document.getElementById("chat-problem");
const takeOverButton = document.getElementById("take-over");
const leaveButton = document.getElementById("leave-chat");
const actionProblem = document.getElementById("action-problem");
const replyForm = document.getElementById("reply-form");
const replyText = document.getElementById("reply-text");
const sendButton = document.getElementById("send-reply");
const takeoverDialog = document.getElementById("takeover-dialog");
const takeoverForm = document.getElementById("takeover-form");
const takeoverName = document.getElementById("takeover-name");
const takeoverCancel = document.getElementById("takeover-cancel");

const WAIT_MS = 3000;

let openUserId = "";
let lastMessageId = "";
let shownIds = new Set();
let checkTimer;
let isChecking = false;

function showProblem(text) {
  chatProblem.textContent = text;
  chatProblem.hidden = text === "";
}

// Kept apart from showProblem, which every successful check clears
function showActionProblem(text) {
  actionProblem.textContent = text;
  actionProblem.hidden = text === "";
}

function formatTime(isoTime) {
  const options = { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" };
  return new Date(isoTime).toLocaleString([], options);
}

// Customers type these texts, so they are only ever set with textContent, never as HTML
function makeElement(tag, className, text) {
  const element = document.createElement(tag);
  element.className = className;
  element.textContent = text;
  return element;
}

function formatWeekTokens(chat) {
  return `${chat.week_tokens.toLocaleString()} tokens (7d)`;
}

function showChatName(chat) {
  chatName.textContent = `${chat.name} · ${formatWeekTokens(chat)}`;
}

function openChat(chat) {
  openUserId = chat.user_id;
  lastMessageId = "";
  shownIds = new Set();
  messageList.replaceChildren();
  showChatName(chat);
  // A half-typed reply must not be sent to the wrong customer
  replyText.value = "";
  showActionProblem("");
  takeOverButton.hidden = true;
  leaveButton.hidden = true;
  replyForm.hidden = true;
  chatIntro.hidden = true;
  chatView.hidden = false;
  checkForUpdates();
}

function makeChatRow(chat) {
  const row = makeElement("button", "chat-row", "");
  row.type = "button";
  row.dataset.userId = chat.user_id;
  const title = makeElement("span", "chat-title", "");
  title.append(makeElement("span", "", chat.name));
  title.append(makeElement("small", "hint", formatWeekTokens(chat)));
  row.append(title);
  row.append(makeElement("span", "hint", chat.last_text));
  row.addEventListener("click", function () {
    openChat(chat);
    markOpenRow();
  });
  return row;
}

function markOpenRow() {
  for (const row of chatList.children) {
    row.classList.toggle("open", row.dataset.userId === openUserId);
  }
}

function showChats(chats, search) {
  // The rows are rebuilt on every check, so keyboard focus has to be put back
  const focusedId = document.activeElement.dataset.userId;
  chatList.replaceChildren();

  for (const chat of chats) {
    const row = makeChatRow(chat);
    chatList.append(row);
    if (chat.user_id === focusedId) {
      row.focus({ preventScroll: true });
    }
    if (chat.user_id === openUserId) {
      showChatName(chat);
    }
  }
  noChats.hidden = chats.length > 0 || search !== "";
  noMatches.hidden = chats.length > 0 || search === "";
  markOpenRow();
}

function scrollToEnd() {
  messageList.scrollTop = messageList.scrollHeight;
}

function makeStepRow(step) {
  const parts = [step.name];
  if (step.seconds !== null) {
    parts.push(`${step.seconds}s`);
  }
  if (step.tokens > 0) {
    parts.push(`${step.tokens} tokens`);
  }
  if (step.status !== "ok") {
    parts.push(step.status);
  }
  const row = makeElement("li", "", parts.join(" · "));
  row.style.marginLeft = `${step.depth * 12}px`;
  return row;
}

async function loadSteps(messageId, box) {
  box.replaceChildren(makeElement("li", "", "Loading..."));

  let response;
  let data;
  try {
    response = await fetch(`/chats/steps?${new URLSearchParams({ message_id: messageId })}`);
    if (response.ok) {
      data = await response.json();
    }
  } catch (error) {
    if (!(error instanceof TypeError)) {
      throw error;
    }
    box.replaceChildren(makeElement("li", "", "Could not reach the server."));
    return;
  }

  if (!response.ok) {
    box.replaceChildren(makeElement("li", "", await response.text()));
    return;
  }
  // LangSmith receives a trace a little after the reply is sent
  if (data.steps.length === 0) {
    box.replaceChildren(makeElement("li", "", "No steps yet. Try again in a few seconds."));
    return;
  }
  box.replaceChildren(...data.steps.map(makeStepRow));
}

// Closing and opening again reloads, so a trace that was still arriving gets completed
function addStepsButton(bubble, messageId) {
  const button = makeElement("button", "steps-button", "Show steps");
  button.type = "button";
  const box = makeElement("ul", "steps", "");
  box.hidden = true;

  button.addEventListener("click", function () {
    box.hidden = !box.hidden;
    button.textContent = box.hidden ? "Show steps" : "Hide steps";
    if (!box.hidden) {
      loadSteps(messageId, box);
    }
  });
  bubble.append(button, box);
}

function makeBubble(message) {
  const bubble = makeElement("div", `bubble from-${message.sender}`, "");

  if (message.image_url) {
    const image = document.createElement("img");
    image.src = message.image_url;
    image.alt = "Product photo";
    // A picture arrives after its bubble and pushes the latest message out of view
    image.addEventListener("load", scrollToEnd);
    bubble.append(image);
  }
  bubble.append(makeElement("span", "", message.text));
  if (message.usage) {
    const { total_tokens, input_tokens, output_tokens } = message.usage;
    const usageText = `${total_tokens} tokens (${input_tokens} in, ${output_tokens} out)`;
    bubble.append(makeElement("small", "", usageText));
  }
  if (message.has_steps) {
    addStepsButton(bubble, message.id);
  }
  bubble.append(makeElement("time", "", formatTime(message.created_at)));
  return bubble;
}

function showNewMessages(messages) {
  // Someone reading older messages should not be pulled down
  const distanceFromEnd = messageList.scrollHeight - messageList.scrollTop - messageList.clientHeight;
  const wasAtEnd = distanceFromEnd < 80;
  let addedCount = 0;

  for (const message of messages) {
    if (shownIds.has(message.id)) {
      continue;
    }
    shownIds.add(message.id);
    messageList.append(makeBubble(message));
    lastMessageId = message.id;
    addedCount = addedCount + 1;
  }

  if (addedCount > 0 && wasAtEnd) {
    scrollToEnd();
  }
}

function showTakeover(takeoverName) {
  const isTakenOver = takeoverName !== "";
  takeOverButton.hidden = isTakenOver;
  leaveButton.hidden = !isTakenOver;
  replyForm.hidden = !isTakenOver;
  leaveButton.textContent = `Leave (${takeoverName})`;
}

// Returns true when the server accepted the action
async function postAction(path, values) {
  showActionProblem("");
  const headers = { "X-CSRFToken": chatView.dataset.csrfToken };

  let response;
  try {
    response = await fetch(path, { method: "POST", headers: headers, body: new URLSearchParams(values) });
  } catch (error) {
    if (!(error instanceof TypeError)) {
      throw error;
    }
    showActionProblem("Could not reach the server.");
    return false;
  }

  // A 400 is an expired form token, and its body is an HTML page
  if (response.status === 400) {
    showActionProblem("Reload the page and try again.");
  } else if (!response.ok) {
    showActionProblem(await response.text());
  }
  checkForUpdates();
  return response.ok;
}

async function takeOver(event) {
  event.preventDefault();
  takeoverDialog.close();
  takeOverButton.disabled = true;
  await postAction("/chats/takeover", { user_id: openUserId, name: takeoverName.value });
  takeOverButton.disabled = false;
}

async function leaveChat() {
  leaveButton.disabled = true;
  await postAction("/chats/leave", { user_id: openUserId });
  leaveButton.disabled = false;
}

async function sendReply(event) {
  event.preventDefault();
  const userId = openUserId;
  const text = replyText.value;

  sendButton.disabled = true;
  const isSent = await postAction("/chats/reply", { user_id: userId, text: text });
  sendButton.disabled = false;

  // Anything typed or opened while sending is left alone
  if (isSent && userId === openUserId && replyText.value === text) {
    replyText.value = "";
  }
}

// Returns false when checking should stop
async function fetchUpdates() {
  const askedUserId = openUserId;
  const askedSearch = chatSearch.value.trim();
  const values = new URLSearchParams({ user_id: askedUserId, after: lastMessageId, search: askedSearch });

  let response;
  let data;
  try {
    response = await fetch(`/chats/updates?${values}`);
    if (response.ok) {
      data = await response.json();
    }
  } catch (error) {
    if (!(error instanceof TypeError)) {
      throw error;
    }
    showProblem("Could not reach the server. Trying again...");
    return true;
  }

  if (response.status === 401) {
    showProblem(await response.text());
    return false;
  }
  if (!response.ok) {
    showProblem(`Something went wrong (${response.status}). Trying again...`);
    return true;
  }

  showProblem("");
  // More may have been typed while this answer was on the way
  if (askedSearch === chatSearch.value.trim()) {
    showChats(data.chats, askedSearch);
  }
  // Another chat may have been clicked while this answer was on the way
  if (askedUserId === openUserId) {
    showNewMessages(data.messages);
    if (askedUserId !== "") {
      showTakeover(data.takeover_name);
    }
  }
  return true;
}

async function checkForUpdates() {
  clearTimeout(checkTimer);
  // The running check schedules the next one, so checks never pile up
  if (isChecking) {
    return;
  }

  isChecking = true;
  const askedUserId = openUserId;
  const askedSearch = chatSearch.value;
  const shouldContinue = await fetchUpdates();
  isChecking = false;

  if (!shouldContinue || document.hidden) {
    return;
  }
  // A chat clicked or a search typed during the check is loaded at once
  const isUpToDate = askedUserId === openUserId && askedSearch === chatSearch.value;
  const delay = isUpToDate ? WAIT_MS : 0;
  checkTimer = setTimeout(checkForUpdates, delay);
}

chatSearch.addEventListener("input", checkForUpdates);
takeOverButton.addEventListener("click", function () {
  takeoverDialog.showModal();
});
takeoverCancel.addEventListener("click", function () {
  takeoverDialog.close();
});
takeoverForm.addEventListener("submit", takeOver);
leaveButton.addEventListener("click", leaveChat);
replyForm.addEventListener("submit", sendReply);

document.addEventListener("visibilitychange", function () {
  if (document.hidden) {
    clearTimeout(checkTimer);
  } else {
    checkForUpdates();
  }
});

checkForUpdates();
