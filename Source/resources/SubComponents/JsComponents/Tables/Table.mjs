export default class Table {
    constructor(tableId, headers, data, tableContainer, caption){
        this.tableId = tableId
        this.headers = headers
        this.data = data
        this.tableContainer = document.getElementById(tableContainer)
        this.caption = caption
        this.thead = document.createElement('thead')
    }

    /**Builds the container for the table */
    buildTable(){
        let tableExists = document.getElementById(this.tableId)
        if(tableExists){
            document.getElementById(this.tableId).remove()
        }
        this.table = document.createElement('table')
        this.captionElement = document.createElement("caption")
        this.captionElement.setAttribute("class", "sr-only")
        this.captionElement.textContent = this.caption + " (column headers are sortable)."
        this.table.appendChild(this.captionElement)
        Object.assign(this.table, {
            id: this.tableId,
            classList: "usa-table usa-table--borderless",
            tabindex: "0",
        })
        document.getElementById(this.tableContainer.id).appendChild(this.table)
        this.tbody = document.createElement('tbody')
    }

    /**Builds the table header for the table */
    buildTableHeader(){
        this.table.appendChild(this.thead)
        this.thead.innerHTML = ""
        let row = document.createElement('tr')
        this.thead.appendChild(row)
        for(let head in this.headers){
            let col = document.createElement('th')
            let btn = document.createElement("button")
            row.appendChild(col)
            let btnText = document.createTextNode(head)
            btn.appendChild(btnText)
            // Note: callers must provide function references or strings compatible with existing usage.
            btn.setAttribute("onclick", this.headers[head])
            col.setAttribute("role", "columnheader")
            col.setAttribute("scope", "col")
            let img = document.createElement('img')
            img.setAttribute("alt", "")
            img.setAttribute('src', '/uswds/img/usa-icons/sort_arrow.svg')
            btn.appendChild(img)
            col.appendChild(btn)
        }
    }

    // sort the Import table data by area symbol before the table is built.
    sortImportTableData() {
        this.data.sort((a, b) => {
            if(Object.keys(a.areasymbols) < Object.keys(b.areasymbols)) {
                return -1;
            }
            if(Object.keys(a.areasymbols) > Object.keys(b.areasymbols)) {
                return 1;
            }
            return 0;
        });
        return this.data;
    }

    // sort the Database table data by area symbol before the table is built.
    sortDBTableData() {
        let jsonData = this.data
        this.data = Object.keys(jsonData).sort((a, b) => a.localeCompare(b)).reduce(
            (obj, key) => {
                obj[key] = jsonData[key];
                return obj;
            },
            {}
        );
        return this.data;
    }
}
