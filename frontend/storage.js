(function () {
  const databaseName = "kiranamind-local-records";
  const storeName = "updates";
  let databasePromise;

  function openDatabase() {
    if (!window.indexedDB) return Promise.reject(new Error("This browser does not support local saved records."));
    if (databasePromise) return databasePromise;

    databasePromise = new Promise((resolve, reject) => {
      const request = window.indexedDB.open(databaseName, 1);
      request.onupgradeneeded = () => {
        const database = request.result;
        if (!database.objectStoreNames.contains(storeName)) {
          database.createObjectStore(storeName, { keyPath: "id" });
        }
      };
      request.onsuccess = () => {
        const database = request.result;
        // Another tab opening a newer version needs this connection to let go,
        // otherwise the upgrade sits blocked until this tab closes.
        database.onversionchange = () => {
          database.close();
          databasePromise = undefined;
        };
        resolve(database);
      };
      // Drop the cached promise on failure: a blocked open (another tab) must
      // not poison every later save/list/delete until the page reloads.
      request.onerror = () => {
        databasePromise = undefined;
        reject(request.error || new Error("Could not open local records."));
      };
      request.onblocked = () => {
        databasePromise = undefined;
        reject(new Error("Close other KiranaMind tabs to finish opening saved records."));
      };
    });
    return databasePromise;
  }

  async function list() {
    const database = await openDatabase();
    return new Promise((resolve, reject) => {
      const request = database.transaction(storeName, "readonly").objectStore(storeName).getAll();
      request.onsuccess = () => resolve(request.result || []);
      request.onerror = () => reject(request.error || new Error("Could not read saved records."));
    });
  }

  async function save(record) {
    const database = await openDatabase();
    return new Promise((resolve, reject) => {
      const transaction = database.transaction(storeName, "readwrite");
      transaction.objectStore(storeName).put(record);
      transaction.oncomplete = () => resolve(record);
      transaction.onerror = () => reject(transaction.error || new Error("Could not save this record."));
      transaction.onabort = () => reject(transaction.error || new Error("Saving this record was interrupted."));
    });
  }

  async function importMany(records) {
    const database = await openDatabase();
    return new Promise((resolve, reject) => {
      const transaction = database.transaction(storeName, "readwrite");
      const store = transaction.objectStore(storeName);
      records.forEach((record) => store.put(record));
      transaction.oncomplete = () => resolve(records.length);
      transaction.onerror = () => reject(transaction.error || new Error("Could not import these records."));
      transaction.onabort = () => reject(transaction.error || new Error("Import was interrupted."));
    });
  }

  function remove(id) {
    if (!id) return Promise.reject(new Error("No saved record was identified for deletion."));
    return openDatabase().then((database) => new Promise((resolve, reject) => {
      const transaction = database.transaction(storeName, "readwrite");
      transaction.objectStore(storeName).delete(id);
      transaction.oncomplete = () => resolve(true);
      transaction.onerror = () => reject(transaction.error || new Error("Could not delete that record."));
      transaction.onabort = () => reject(transaction.error || new Error("Deleting that record was interrupted."));
    }));
  }

  window.KiranaStore = { list, save, importMany, remove };
})();
