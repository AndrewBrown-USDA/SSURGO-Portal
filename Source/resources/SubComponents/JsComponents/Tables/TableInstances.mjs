import * as Constants from '../Constants.mjs';
import TreeViewTable from './TreeViewTable.mjs';
import CheckboxTable from './CheckboxTable.mjs';
// Factory functions to allow dependency injection (e.g. for tests)
export function createDatabaseTreeViewTable() {
    return new TreeViewTable(
        Constants.databaseTreeViewTableId,
        Constants.databaseTreeViewHeaders,
        [],
        "databaseTreeViewTableContainer",
        "databaseTextBox",
        "clickablePathOL",
        "databaseSearchText",
        true,
        Constants.databaseTreeViewTableCaption,
        Constants.databaseTableRequest,
        "landingPageContainer",
        ["selectDatabaseBrowseBtn"]
    );
}

export function createImportTreeViewTable() {
    return new TreeViewTable(
        Constants.importTreeViewTableId,
        Constants.ssurgoTreeViewHeaders,
        [],
        "importTreeViewTableContainer",
        "ssaTextBox",
        "ssaClickablePathOL",
        "ssaSearchTextbox",
        false,
        Constants.importTreeViewTableCaption,
        Constants.pretestImportCandidatesRequest,
        "selectSSAPage",
        ["selectImportFolderCardBtn", "selectedFolderNameBrowseBtn"]
    );
}

export function createDownloadTreeViewTable() {
    return new TreeViewTable(
        Constants.downloadTreeViewTableId,
        Constants.downloadTreeViewHeaders,
        [],
        "downloadTreeViewTableContainer",
        "downloadTextBox",
        "downloadClickablePathContainer",
        "downloadSearchTextbox",
        false,
        Constants.downloadTreeViewTableCaption,
        "downloadpath",
        "downloadPageContainer",
        ["selectedDownloadFolderNameBrowseBtn"],
        ["downloadPageContainer", "selectDownloadPage"]
    );
}

// Checkbox table factories accept optional injected button elements
export function createImportTable({ importBtn } = {}) {
    const importBtnElem = importBtn !== undefined
        ? importBtn
        : (typeof document !== 'undefined' ? document.getElementById('importBtn') : null);

    return new CheckboxTable(
        Constants.importTableId,
        Constants.importTableHeaders,
        [],
        Constants.importTableContainer,
        'selectDeselectAllSSA',
        'Select Folder',
        'Select All Folders',
        importBtnElem,
        'importCheckbox',
        'folderCheckbox',
        'folderRecordCounter',
        Constants.importTableCaption,
        '',
        '',
        '',
        '',
        []
    );
}

export function createDatabaseTable({ deleteBtn } = {}) {
    const deleteBtnElem = deleteBtn !== undefined
        ? deleteBtn
        : (typeof document !== 'undefined' ? document.getElementById('deleteBtn') : null);

    return new CheckboxTable(
        Constants.dbTableId,
        Constants.dbTableHeaders,
        [],
        Constants.dbTableContainer,
        'selectDeselectAllDatabase',
        'Select Database Inventory',
        'Select All Database Inventory',
        deleteBtnElem,
        'deleteCheckbox',
        'dataCheckbox',
        'databaseRecordCounter',
        Constants.dbTableCaption,
        'toggleDbOutdatedSsaInfoDiv',
        'outdatedDbSsaInfoText',
        'toggleDbNonExistingSsaInfoDiv',
        'nonExistingDbSsaInfoText',
        []
    );
}

// Convenience initializer to create all default instances (uses `document`)
export function createDefaultTables() {
    return {
        databaseTreeViewTable: createDatabaseTreeViewTable(),
        importTreeViewTable: createImportTreeViewTable(),
        downloadTreeViewTable: createDownloadTreeViewTable(),
        importTable: createImportTable(),
        databaseTable: createDatabaseTable()
    };
}

// Backwards-compatible placeholders for default instances. Populate after module evaluation
// to avoid circular initialization errors when other modules import these bindings.
export const databaseTreeViewTable = {};
export const importTreeViewTable = {};
export const downloadTreeViewTable = {};
export const importTable = {};
export const databaseTable = {};

// Populate placeholders in a microtask so that dependent modules finish initializing first.
Promise.resolve().then(() => {
    try {
        const defaults = createDefaultTables();

        // Helper to copy instance behavior into placeholder objects
        const hydrate = (placeholder, instance) => {
            if (!instance) return;
            Object.setPrototypeOf(placeholder, Object.getPrototypeOf(instance));
            Object.getOwnPropertyNames(instance).forEach(name => {
                // copy properties (including functions) onto placeholder
                try { placeholder[name] = instance[name]; } catch (e) {}
            });
        };

        hydrate(databaseTreeViewTable, defaults.databaseTreeViewTable);
        hydrate(importTreeViewTable, defaults.importTreeViewTable);
        hydrate(downloadTreeViewTable, defaults.downloadTreeViewTable);
        hydrate(importTable, defaults.importTable);
        hydrate(databaseTable, defaults.databaseTable);
    }
    catch (e) {
        // If something fails during hydration, log to console but don't throw during module load
        console.error('Error initializing default table instances:', e);
    }
});