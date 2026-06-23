const STORAGE_KEY = "todo-app-items";

const todoForm = document.getElementById("todo-form");
const todoInput = document.getElementById("todo-input");
const todoList = document.getElementById("todo-list");
const emptyMessage = document.getElementById("empty-message");
const todoCount = document.getElementById("todo-count");
const clearCompletedBtn = document.getElementById("clear-completed");

let todos = loadTodos();

function loadTodos() {
  try {
    const saved = localStorage.getItem(STORAGE_KEY);
    return saved ? JSON.parse(saved) : [];
  } catch {
    return [];
  }
}

function saveTodos() {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(todos));
}

function createId() {
  return Date.now().toString(36) + Math.random().toString(36).slice(2, 7);
}

function addTodo(text) {
  const trimmed = text.trim();
  if (!trimmed) return;

  todos.push({ id: createId(), text: trimmed, completed: false });
  saveTodos();
  render();
  todoInput.value = "";
  todoInput.focus();
}

function toggleTodo(id) {
  const todo = todos.find((item) => item.id === id);
  if (!todo) return;

  todo.completed = !todo.completed;
  saveTodos();
  render();
}

function deleteTodo(id) {
  todos = todos.filter((item) => item.id !== id);
  saveTodos();
  render();
}

function clearCompleted() {
  todos = todos.filter((item) => !item.completed);
  saveTodos();
  render();
}

function updateCount() {
  const remaining = todos.filter((item) => !item.completed).length;
  todoCount.textContent = `${remaining}개 남음`;

  const hasCompleted = todos.some((item) => item.completed);
  clearCompletedBtn.hidden = !hasCompleted;
}

function createTodoElement(todo) {
  const li = document.createElement("li");
  li.className = "todo-item" + (todo.completed ? " completed" : "");
  li.dataset.id = todo.id;

  const checkbox = document.createElement("input");
  checkbox.type = "checkbox";
  checkbox.className = "todo-checkbox";
  checkbox.checked = todo.completed;
  checkbox.addEventListener("change", () => toggleTodo(todo.id));

  const span = document.createElement("span");
  span.className = "todo-text";
  span.textContent = todo.text;

  const deleteBtn = document.createElement("button");
  deleteBtn.type = "button";
  deleteBtn.className = "btn-delete";
  deleteBtn.textContent = "삭제";
  deleteBtn.addEventListener("click", () => deleteTodo(todo.id));

  li.append(checkbox, span, deleteBtn);
  return li;
}

function render() {
  todoList.innerHTML = "";

  todos.forEach((todo) => {
    todoList.appendChild(createTodoElement(todo));
  });

  emptyMessage.hidden = todos.length > 0;
  updateCount();
}

todoForm.addEventListener("submit", (event) => {
  event.preventDefault();
  addTodo(todoInput.value);
});

clearCompletedBtn.addEventListener("click", clearCompleted);

render();
