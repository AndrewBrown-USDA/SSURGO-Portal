import * as Constants from './Constants.mjs'
import {sendRequest} from './GeneralHelpers.mjs'
import sdvAggregationParams from './DTO/sdvAggregationParams.mjs'
import sdvAttributeRules from './DTO/sdvAttributeRules.mjs'

export default class SDVFunctions {
    static aggregationRuleResponse = null
/**Returns a list of SDV Attributes nested by SDV Folder*/
    static async getSDVAttributesByFolder() {
        const sdvAttributesByFolderRequest = {'request' : Constants.getSDVAttributesByFolderRequest, 'database' : Constants.GlobalVariables.databasePath}
        let response = await sendRequest(sdvAttributesByFolderRequest)
        if(response && response.recordlist){
            SDVFunctions.populateSdvFolders(response.recordlist)
        }
    }

    /**Populates the left pane menu with the SDV Folder list under the 'Soil Data Viewer' tab*/
    static populateSdvFolders(sdvAttributesByFolders) {
        let sdvFolderList = document.getElementById("SDVFolderList")
        //clear out elements to always start fresh after selecting a database
        sdvFolderList.innerHTML = ""
        // $("#sdvRatingOptions").hide()
        // document.getElementById("requiredOptionsBody").innerHTML = ""
        // document.getElementById("sdvAdvancedOptionsBody").innerHTML = ""

        if (!sdvAttributesByFolders === undefined || !sdvAttributesByFolders.length == 0) {
            for (let sdvFolder in sdvAttributesByFolders) {
                // Create an unordered list, list item, and button
                let sdvSubFolderList = document.createElement('ul')
                let listItem = document.createElement('li')
                Object.assign(listItem, {
                    classList: 'usa-accordion sdvListAccordion',
                    id: `sdv-list-accordion-${sdvFolder}`,
                })
                let folderButton = document.createElement('button')
                listItem.appendChild(folderButton)
                let sdvAttributesListId = 'sdvAttributesList' + sdvFolder
                Object.assign(folderButton, {
                    type: 'button',
                    innerHTML: sdvAttributesByFolders[sdvFolder]["foldername"],
                    classList: 'usa-accordion__button sdvFolderListItem',
                    // sdvFolderListItem: rating option category name/header
                    id: `sdv-folder-id-${sdvFolder}`,
                    ariaExpanded: 'false',
                })
                folderButton.setAttribute('aria-controls', sdvAttributesListId)
                Object.assign(sdvSubFolderList, {
                    id: sdvAttributesListId,
                    classList: 'usa-accordion__content sdvAttributesList',
                    hidden: true,
                })

                let newDisplayedFolderDescription = sdvAttributesByFolders[sdvFolder]["folderdescription"]
                newDisplayedFolderDescription = newDisplayedFolderDescription.replace(/\s+/g, ' ').trim()
                let newDisplayedFolderName = sdvAttributesByFolders[sdvFolder]["foldername"]
                // GETTING FOLDER DESCRIPTION AND NAME
                folderButton.setAttribute('description', newDisplayedFolderDescription)
                folderButton.setAttribute('name', newDisplayedFolderName)
                folderButton.setAttribute('attributeKey', "")
                folderButton.addEventListener("click", (e) => {SDVFunctions.placeData(e)})

                $(".listedAttributeItem").click(function () {
                    $(this).ariaExpanded = $(this).ariaExpanded !== 'true';
                    $(this).hidden = false;
                });

                if (sdvAttributesByFolders[sdvFolder]["attributes"].length > 0) {
                    for (let sdvAttribute in sdvAttributesByFolders[sdvFolder]["attributes"]) {
                        let sdvAttributesList = document.createElement('li')
                        let attributeListItem = document.createElement('button')
                        let newDisplayedAttributeName = sdvAttributesByFolders[sdvFolder]["attributes"][sdvAttribute]["attributename"]
                        let attributeKey = sdvAttributesByFolders[sdvFolder]["attributes"][sdvAttribute]["attributekey"]
                        attributeListItem.innerText = newDisplayedAttributeName
                        attributeListItem.setAttribute('tabindex', '0')
                        attributeListItem.setAttribute('class', 'listedAttributeItem')
                        attributeListItem.setAttribute('folderName', newDisplayedFolderName)
                        // listedAttributeItem: individual rating option
                        Object.assign(sdvAttributesList, {
                            classList: 'sdvListAttribute',
                            id: `sdv-li-attr-id-${sdvAttribute}`,
                        })
                        listItem.appendChild(sdvSubFolderList)
                        sdvSubFolderList.appendChild(sdvAttributesList)
                        sdvAttributesList.appendChild(attributeListItem)

                        let newDisplayedAttributeDescription = sdvAttributesByFolders[sdvFolder]["attributes"][sdvAttribute]["attributedescription"]
                        // Using regex to replace new lines and carraige returns with HTML line breaks for formatting,
                        // then remove white space and double qoutes inside of strings
                        newDisplayedAttributeDescription = newDisplayedAttributeDescription.replace(/\"/g, "''").replace(/\r\n|\n|\r/g, '<br>').replace(/\"|\s+/g, ' ').trim()
                        attributeListItem.setAttribute('description', newDisplayedAttributeDescription)
                        attributeListItem.setAttribute('name', newDisplayedAttributeName)
                        attributeListItem.setAttribute('attributeKey', attributeKey)
                        attributeListItem.addEventListener("click", (e) => {SDVFunctions.placeData(e)})
                    }
                }
                sdvFolderList.appendChild(listItem)
            }
        } else {
            let listItem = document.createElement('li')
            listItem.innerText = "No Folders Exist!"
            sdvFolderList.appendChild(listItem)
        }
    }

    /**This function places the SDV folder/attribute descriptions and name*/
    static async placeData(event){
        let interpTypeName = $("#interpTypeName")
        let selectMsg = $("#sdvSelectMessage")
        let aggregationName = $("#aggregationName")
        let sdvFolderDescription = $("#sdvFolderDescription")
        let description = event.target.getAttribute('description')
        let folderOrAttributeName = event.target.getAttribute('name')
        let attributeKey = event.target.getAttribute('attributeKey')
        //Send a request off to the DL Core to reterive the SDV Rating Options
        //Executing this request/ calling the populateSdvRatingOptions() function from inside the placeData seems strange
        //This logic might get re-worked/ re-structured (moved out of placeData() in an upcoming story)
        if (attributeKey != '') {
            selectMsg.hide()
            $("#sdvFolderDescription").hide()
            aggregationName.text(folderOrAttributeName)
            interpTypeName.text(event.target.getAttribute('folderName'))
            const sdvRatingOptionsRequest = {'request' : Constants.getSDVRatingOptions, 'database' : Constants.GlobalVariables.databasePath, 'attributekey' : attributeKey.toString()}
            let response = await sendRequest(sdvRatingOptionsRequest)
            if(response && response.sdvAttributeRecords[0]){
                SDVFunctions.aggregationRuleResponse = new sdvAttributeRules(response['sdvAttributeRecords'][0])
            }
            $("#ratingDescText").html(description)
            SDVFunctions.populateSdvRatingOptions(response)
            aggregationName.show()
            $("#sdvRatingOptions, #sdvRatingOptionsContainer").show()
            SDVFunctions.checkEnableViewData()
        } else {
            interpTypeName.text(folderOrAttributeName)
            $("#aggMethDesc, #ratingDescText").html("")
            $(".hideSdvDescription, #sdvRatingOptionsContainer").hide()
            aggregationName.hide()
            sdvFolderDescription.show()
            selectMsg.show()
            sdvFolderDescription.text(description)
            //If a folder is selected, clear the Rating Options Container and disable the view data button
            $("#viewDataBtn").prop('disabled', true)
        }
    }

    static populateSdvRatingOptions(response)
    {
        let attributeRecords = response.sdvAttributeRecords[0]
        let algorithmRecords = response.sdvAlgorithmRecords
        let basicOptionRecords = response.basicoptions
        let ratingOptionsContainer = document.getElementById('sdvRatingOptions')
        //let sdvAggregationDesc = document.getElementById('sdvRatingDescriptions')
        $("#requiredOptionsBody, #sdvAdvancedOptionsBody").html("")
        $("#sdvRequiredOptionsContainer, #sdvAdvancedOptionsContainer").hide()
        $("#ratingDesc, #sdvRatingOptions, #interpTypeDesc").show()

        //Group 1: Basic Options / Data Selection Options
        if (SDVFunctions.getAttributeValue(attributeRecords, 'primaryconcolname').length > 0 && basicOptionRecords != null) {
            if (typeof basicOptionRecords == "string") {
                let emptyDictMessage = document.createElement('p')
                emptyDictMessage.innerHTML = basicOptionRecords
                $("#requiredOptionsBody").append(emptyDictMessage)
                $("#sdvRequiredOptionsContainer").show()
                return;
            }

            //Create div & label for the entire Basic Options Control
            // Structure: basicOptionsDiv > primaryConstraintDropdownLabel
            //                            > basicOptionsComponent > primaryConstraintDropdown > options
            let basicOptionsDiv = document.createElement('div')
            basicOptionsDiv.id = 'basicOptionsDivId'
            let basicOptionsComponent = document.createElement('div')
            basicOptionsComponent.id = 'basicOptionsComponentId'
            basicOptionsComponent.setAttribute('class', 'usa-combo-box')

            // <---------------start primary constraint section--------------->

            //Create primary constraint fields - Create label and dropdown
            let primaryConstraintDropdown = document.createElement('select')
            primaryConstraintDropdown.setAttribute('tabindex', '-1')
            Object.assign(primaryConstraintDropdown, {
                id: 'primaryConstraintDropdownId',
                name: 'primaryConstraintDropdown',
                classList: 'usa-select usa-sr-only usa-combo-box__select',
                ariaHidden: 'true',
            })

            let primaryConstraintDropdownLabel = document.createElement('label')
            primaryConstraintDropdownLabel.setAttribute('for', 'comboBoxInputFieldId')
            Object.assign(primaryConstraintDropdownLabel, {
                id: 'primaryConstraintDropdownLabelId',
                classList: 'usa-label',
                innerHTML: `${attributeRecords.primaryconstraintlabel}:&nbsp`,
                ariaLabelledby: 'primaryConstraintDropdownLabel',
            })

            //Append the primary constraint options to dropdown list
            for (let val in basicOptionRecords) {
                let option = document.createElement('option')
                option.name = basicOptionRecords[val]['primaryconstraint']
                option.value = basicOptionRecords[val]['primaryconstraint']
                option.innerText = basicOptionRecords[val]['primaryconstraint']
                primaryConstraintDropdown.append(option)
            }

            basicOptionsComponent.append(primaryConstraintDropdown)
            basicOptionsDiv.append(primaryConstraintDropdownLabel)
            basicOptionsDiv.append(basicOptionsComponent)

            //Create USWDS Combo Box component

            // Structure of components: (all in basicOptionsComponent div with 'usa-combo-box' class)
            //      <input> </input>
            //      <span clear-input-wrapper> <button>clear input btn (x)</button> </span>
            //      <span> separator </span>
            //      <span toggle-list-wrapper> <button>dropwdown arrow</button> </span>
            //      <ul combo-box-list> <li></li> <li></li> ... </ul>
            //      <div class='sr-only'> </div>
            //      <span>sr-only message</span>

            // create input - all add to basicOptionsComponent
            let comboBoxInputField = document.createElement('input')
            Object.assign(comboBoxInputField, {
                id: 'comboBoxInputFieldId',
                name: 'comboBoxInputField',
                type: 'text',
                classList: 'usa-combo-box__input',
                role: 'combobox',
                ariaOwns: 'comboBoxDropdownListId',
                ariaControls: 'comboBoxDropdownListId',
                ariaExpanded: 'false',
                ariaAutocomplete: 'list',
                ariaDescribedby: 'comboBoxInputField--assistiveHint',
                autocapitalize: 'off',
                autocomplete: 'off',
            })

            basicOptionsComponent.append(comboBoxInputField)

            // create span
            let comboBoxClearInputWrapper = document.createElement('span')
            Object.assign(comboBoxClearInputWrapper, {
                id: 'comboBoxClearInputWrapperId',
                name: 'comboBoxClearInputWrapper',
                classList: 'usa-combo-box__clear-input__wrapper',
                tabindex: '-1',
            })
                // create btn
            let comboBoxClearInputButton = document.createElement('button')
            Object.assign(comboBoxClearInputButton, {
                id: 'comboBoxClearInputButtonId',
                name: 'comboBoxClearInputButton',
                type: 'button',
                classList: 'usa-combo-box__clear-input',
                ariaLabel: 'Clear the select contents',
                value: '&nbsp;',
            })

            comboBoxClearInputWrapper.append(comboBoxClearInputButton)
            basicOptionsComponent.append(comboBoxClearInputWrapper)


            // create span - separator
            let comboBoxSeparator = document.createElement('span')
            Object.assign(comboBoxSeparator, {
                id: 'comboBoxSeparatorId',
                name: 'comboBoxSeparator',
                classList: 'usa-combo-box__input-button-separator',
                value: '&nbsp;',
            })

            basicOptionsComponent.append(comboBoxSeparator)

            // create span
            let comboBoxToggleListWrapper = document.createElement('span')
            Object.assign(comboBoxToggleListWrapper, {
                id: 'comboBoxToggleListWrapperId',
                name: 'comboBoxToggleListWrapper',
                classList: 'usa-combo-box__toggle-list__wrapper',
                tabindex: '-1',
            })
                // create button - dropdown icon
            let comboBoxDropdownButton = document.createElement('button')
            Object.assign(comboBoxDropdownButton, {
                id: 'comboBoxDropdownButtonId',
                name: 'comboBoxDropdownButton',
                type: 'button',
                classList: 'usa-combo-box__toggle-list',
                ariaLabel: 'Toggle the dropdown list',
                value: '&nbsp;',
                tabindex: '-1',
            })

            comboBoxToggleListWrapper.append(comboBoxDropdownButton)
            basicOptionsComponent.append(comboBoxToggleListWrapper)

            // create ul
            let comboBoxDropdownList = document.createElement('ul')
            Object.assign(comboBoxDropdownList, {
                id: 'comboBoxDropdownListId',
                name: 'comboBoxDropdownList',
                tabindex: '-1',
                classList: 'usa-combo-box__list',
                role: 'listbox',
                ariaLabelledby: 'Primary constraint label',
                hidden: 'hidden',
            })
                // for-loop <li>
            //Append the primary constraint options to dropdown list
            for (let val in basicOptionRecords) {
                let comboBoxOption = document.createElement('li')
                let idx = `basicOptionRecords--option-${val}`
                val = basicOptionRecords[val]['primaryconstraint']
                Object.assign(comboBoxOption, {
                    id: `comboBoxDropdownListId--option-${idx}`,
                    name: val,
                    value: val,
                    innerText: val,
                    classList: 'usa-combo-box__list-option',
                    ariaSetsize: Object.keys(basicOptionRecords).length,
                    ariaPosinset: idx+1,
                    ariaSelected: 'false',
                    role: 'option',
                    dataValue: val,
                })
                comboBoxDropdownList.append(comboBoxOption)
            }

            basicOptionsComponent.append(comboBoxDropdownList)

            // create div - sr only
            let comboBoxStatus = document.createElement('div')
            Object.assign(comboBoxStatus, {
                id: 'comboBoxStatusId',
                name: 'comboBoxStatus',
                classList: 'usa-combo-box__status usa-sr-only',
                role: 'status',
            })

            basicOptionsComponent.append(comboBoxStatus)

            // create span - sr only msg
            let comboBoxAssistiveHint = document.createElement('span')
            Object.assign(comboBoxAssistiveHint, {
                id: 'comboBoxAssistiveHintId',
                classList: 'usa-sr-only',
                innerHTML: 'When autocomplete results are available use up and down arrows to review and enter to select. Touch device users, explore by touch or with swipe gestures.',
            })

            basicOptionsComponent.append(comboBoxAssistiveHint)
            // <---------------end primary constraint section--------------->

            // <---------------start secondary constraint section--------------->
            let secondaryOptionText = document.createElement('p')
            let secondaryOptionValueList = basicOptionRecords.find(record => record.primaryconstraint === primaryConstraintDropdown.value)['secondaryconstraint']
            Object.assign(secondaryOptionText, {
                id: 'secondaryOptionTextId',
                style: 'display: none',
                innerText: secondaryOptionValueList === undefined ? undefined : secondaryOptionValueList[0]
            })

            //Create secondary constraint fields - Create label and dropdown
            let secondaryConstraintDropdown = document.createElement('select')
            Object.assign(secondaryConstraintDropdown, {
                id: 'secondaryConstraintDropdownId',
                classList: 'usa-select',
                style: 'display: none',
            })

            let secondaryConstraintLabel = document.createElement('label')
            Object.assign(secondaryConstraintLabel, {
                id: 'secondaryConstraintLabelId',
                classList: 'usa-label',
                style: 'display: none',
                innerHTML: `${attributeRecords.secondaryconstraintlabel}:&nbsp`,
            })

            basicOptionsDiv.append(secondaryConstraintLabel)
            basicOptionsDiv.append(secondaryOptionText)
            basicOptionsDiv.append(secondaryConstraintDropdown)

            //Add onchange for primary constraint dropdown to determine whether secondary constraint dropdown is displayed or not
            comboBoxInputField.onchange = function() {
                //selected = comboBoxInputField.value
                let secondaryOptions = basicOptionRecords.find(record => record.primaryconstraint === comboBoxInputField.value)
                secondaryOptions = secondaryOptions === undefined ? undefined : secondaryOptions["secondaryconstraint"]
                if (!secondaryOptions) {
                    // show nothing and exit function
                    secondaryConstraintDropdown.style.display = 'none'
                    secondaryOptionText.style.display = 'none'
                    secondaryConstraintLabel.style.display = 'none'
                    return
                }
                else if (secondaryOptions.length > 1) {
                    //Has multiple secondary constraint options - display dropdwon

                    //Append the secondary constraint options to dropdown list
                    document.querySelectorAll('#secondaryConstraintDropdownId option').forEach(option => option.remove())
                    for (let option in secondaryOptions) {
                        const val = secondaryOptions[option]
                        const optionEl = document.createElement('option')
                        optionEl.name = val
                        optionEl.value = val
                        optionEl.innerText = val
                        secondaryConstraintDropdown.append(optionEl)
                    }

                    secondaryConstraintLabel.style.display = 'block'
                    secondaryConstraintDropdown.style.display = 'block'
                    secondaryConstraintLabel.setAttribute('for', 'secondaryConstraintDropdownId')
                    secondaryOptionText.style.display = 'none'
                } else if (secondaryOptions.length == 1) {
                    //Has only one secondary constraint option - display that and hide dropdown
                    secondaryConstraintLabel.style.display = 'block'
                    secondaryConstraintDropdown.style.display = 'none'
                    secondaryOptionText.innerHTML = secondaryOptions[0]
                    secondaryOptionText.style.display = 'block'
                }
            }
            // <---------------end secondary constraint section--------------->
            $("#requiredOptionsBody").append(basicOptionsDiv)
        }

        //Group 2: Aggregatinon Method / Data Selection Options
        let lookupValue = []
        if (attributeRecords['complevelattribflag'] == false) {
            lookupValue = ['No Aggregation Necessary']
        } else if ((SDVFunctions.getAttributeValue(attributeRecords, 'algorithmname').toLowerCase()) == 'percent present') {
            lookupValue = ['Percent Present']
        } else if ((SDVFunctions.getAttributeValue(attributeRecords, 'algorithmname').toLowerCase() == 'weighted average') && (SDVFunctions.getAttributeValue(attributeRecords, 'attributetype').toLowerCase() == 'interpretation')) {
            lookupValue = ['Weighted Average']
        } else if ((SDVFunctions.getAttributeValue(attributeRecords, 'attributetype').toLowerCase() == 'interpretation') && (attributeRecords['ruledesign(2)'] == 1) || (attributeRecords['ruledesign(2)'] == 2)) {
            lookupValue = ['Dominant Condition', 'Dominant Component', 'Most Limiting', 'Least Limiting']
        } else if ((SDVFunctions.getAttributeValue(attributeRecords, 'attributelogicaldatatype').toLowerCase() == 'integer') || (SDVFunctions.getAttributeValue(attributeRecords, 'attributelogicaldatatype').toLowerCase() == 'float')) {
            lookupValue = ['Dominant Condition', 'Dominant Component', 'Weighted Average', 'Minimum or Maximum']
        } else if (SDVFunctions.getAttributeValue(attributeRecords, 'tiebreakdomainname').length > 0) {
            lookupValue = ['Dominant Condition', 'Dominant Component', 'Minimum or Maximum']
        } else {
            lookupValue = ['Dominant Condition', 'Dominant Component']
        }

        //Create a dropdown list, then append the aggregation methods to it
        let aggregationMethodDropdown = document.createElement('select')
        aggregationMethodDropdown.id = 'aggregationMethodDropdownId'
        aggregationMethodDropdown.setAttribute('class', 'usa-select')
        let dropdownLabel = document.createElement('label')
        dropdownLabel.setAttribute('for', 'aggregationMethodDropdownId')
        dropdownLabel.setAttribute('class', 'usa-label')
        dropdownLabel.innerHTML = 'Aggregation Method:&nbsp'
        let aggMethDesc = document.getElementById("aggMethDesc")
        aggMethDesc.innerHTML = response.descriptions.V0

        //Create descriptions for aggregation methods
        let name, value
        for (let item in algorithmRecords) {
            if (lookupValue.includes(algorithmRecords[item].algorithmname)) {
                name = algorithmRecords[item].algorithmname
                value = algorithmRecords[item].algorithmdescription
            }
            else{
                continue
            }

            let aggregationDiv = document.createElement("div")
            let aggregationButton = document.createElement("button")
            let aggregationText = document.createElement("p")
            Object.assign(aggregationButton, {
                id: `${name}Button`,
                classList: "usa-accordion__heading usa-accordion__button",
                innerText: name

            })
            aggregationButton.setAttribute('aria-controls', `${name}Text`)
            aggregationButton.setAttribute('aria-expanded', false)

            Object.assign(aggregationText,{
                id: `${name}Text`,
                classList: "usa-accordion__content",
                innerHTML: value,
                hidden: true
            })
            aggMethDesc.appendChild(aggregationDiv)
            aggregationDiv.appendChild(aggregationButton)
            aggregationDiv.appendChild(aggregationText)
        }

        // If there's only one Aggregation Method available, then just display the text
        if (lookupValue.length == 1) {
            let aggMethodLabel = document.createElement('label')
            aggMethodLabel.innerHTML = "Aggregation Method:"
            aggMethodLabel.setAttribute("for", "aggregationMethodDropdownId")
            let aggMethodValue = Object.assign(document.createElement("p"), {
                "id" : "aggregationMethodDropdownId",
                "value": lookupValue[0]
                }
            )
            aggMethodValue.innerText = lookupValue[0]
            $("#sdvAdvancedOptionsBody").append(aggMethodLabel, aggMethodValue)
            $("#aggMethDescParent").show()
        } else {
            //Iterate through the algorithmRecords and generate dropdown options for every matching lookupValue
            let i = 0
            for (const val in algorithmRecords) {
                if (lookupValue.includes(algorithmRecords[val].algorithmname)) {
                    i++
                    const option = document.createElement('option')
                    option.name = algorithmRecords[val].algorithmname
                    option.value = algorithmRecords[val].algorithmname
                    option.innerText = algorithmRecords[val].algorithmname
                    option.setAttribute('DescriptionId', 'A' + algorithmRecords[val].algorithmsequence.toString())
                    aggregationMethodDropdown.append(option)
                    //Set the selected aggregation method to the recommended default setting
                    if(algorithmRecords[val].algorithmname == response.sdvAttributeRecords[0].algorithmname){
                        aggregationMethodDropdown.selectedIndex = i - 1
                    }
                }
            }

            //Append the label and Aggregation Method Dropdown to a div, then append the div to the ratingOptionsContainer
            let div = document.createElement('div')
            div.append(dropdownLabel)
            div.append(aggregationMethodDropdown)
            $("#sdvAdvancedOptionsBody").append(div)
            $("#aggMethDescParent").show()
        }
        //Group 3: Component Percent Cutoff
        if (attributeRecords['complevelattribflag'] == true) {
            let compPercentCutoffDiv = document.createElement('div')
            let compPercentCutoffValue = attributeRecords['componentpercentcutoff']
            let compPercentCutoffControl = document.createElement('input')
            Object.assign(compPercentCutoffControl, {
                id: 'compPercentCutoffId',
                name: 'compPercentCutoff',
                type: 'number',
                value: compPercentCutoffValue,
                tabindex: '0',
                classList: 'usa-input',
            })
            let compPercentCutoffLabel = document.createElement('label')
            Object.assign(compPercentCutoffLabel, {
                classList: 'usa-label',
                innerHTML: 'Component % Cutoff:&nbsp',
            })
            compPercentCutoffLabel.setAttribute('for', compPercentCutoffControl.id)
            compPercentCutoffDiv.append(compPercentCutoffLabel, compPercentCutoffControl)
            //Create and add validation text
            let validationText = document.createElement('p')
            Object.assign(validationText, {
                id: 'validationTextId',
                style: 'display: none',
                classList: 'validationText',
            })
            compPercentCutoffDiv.appendChild(validationText)
            SDVFunctions.populateRatingDescriptions($("#compPerCutoffDescText"), response.descriptions.V1)
            $("#compPerCutoffDesc").show()
            $("#sdvAdvancedOptionsBody").append(compPercentCutoffDiv)
        }
        else{
            $("#compPerCutoffDesc").hide()
        }

        //Group 4: Tie-break Rule
        let tieBreakFieldset = Object.assign(document.createElement('fieldset'), {className:'usa-fieldset'})
        let tieBreakLabel = Object.assign(document.createElement('legend'), {className:'usa-legend', innerHTML:'Tie Break Rule: '})

        tieBreakFieldset.append(tieBreakLabel)
        let tieBreakOptions = {}
        let lowLabel = SDVFunctions.getAttributeValue(attributeRecords, 'tiebreaklowlabel').length == 0 ? "Lower" : SDVFunctions.getAttributeValue(attributeRecords, "tiebreaklowlabel")
        let highLabel = SDVFunctions.getAttributeValue(attributeRecords, 'tiebreakhighlabel').length == 0 ? "Higher" : SDVFunctions.getAttributeValue(attributeRecords, "tiebreakhighlabel")
        tieBreakOptions[lowLabel] = false
        tieBreakOptions[highLabel] = true

        //Iterate through the two options and generate radio button controls
        for (const option in tieBreakOptions) {
            let tieBreakDiv = Object.assign(document.createElement('div'), {className:'usa-radio'})

            let input = Object.assign(document.createElement('input'), {
                className:'sdvRadioButtonControls',
                type:'radio',
                tieBreakValue:tieBreakOptions[option],
                name:'tieBreakRuleControl',
                id:`tieBreak${tieBreakOptions[option] === false ? 'Lower' : 'Higher'}`
            })
            input.setAttribute('DescriptionID', 'V2')
            input.setAttribute('class', 'usa-radio__input')

            let label = Object.assign(document.createElement('label'), {
                innerText:option,
                classList:'sdvRadioButtonControls usa-radio__label'
            })
            label.setAttribute('for', `tieBreak${tieBreakOptions[option] === false ? 'Lower' : 'Higher'}`)

            //Set the Default checked value based on the value in the 'tiebreakrule' column
            if (attributeRecords['tiebreakrule'] == input.tieBreakValue) input.checked = true

            //Always show the controls, but disable them when optionflag == false
            if (attributeRecords['tiebreakruleoptionflag'] == false) input.disabled = true

            tieBreakDiv.appendChild(input)
            tieBreakDiv.append(label)
            tieBreakFieldset.append(tieBreakDiv)
        }
        SDVFunctions.populateRatingDescriptions($("#tieBreakRuleDescText"), response.descriptions.V2)
        $("#tieBreakRuleDesc").show()
        $("#sdvAdvancedOptionsBody").append(tieBreakFieldset)

        //Group 5: Interpret Nulls as Zero
        //Only generate/ display the Interpret Nulls as Zero control when the if statement conditions are met
        if (attributeRecords['complevelattribflag'] == true && SDVFunctions.getAttributeValue(attributeRecords, 'attributetype').toLowerCase() == 'property'
            && (SDVFunctions.getAttributeValue(attributeRecords, 'attributelogicaldatatype').toLowerCase() == 'integer' || SDVFunctions.getAttributeValue(attributeRecords, 'attributelogicaldatatype').toLowerCase() == 'float')) {
            let interpretNullFieldset = Object.assign(document.createElement('fieldset'), {className:'usa-fieldset'})

            let interpretNullLegend = Object.assign(document.createElement('legend'), {className:'usa-legend', innerHTML:'Interpret Nulls as Zero:'})
            interpretNullFieldset.append(interpretNullLegend)

            let interpretNullOptions = {}
            interpretNullOptions['Yes'] = true
            interpretNullOptions['No'] = false

            //Iterate through the two options and generate radio button controls
            for (let option in interpretNullOptions) {
                let interpretNullsDiv = Object.assign(document.createElement('div'), {className:'usa-radio'})

                let interpretNullInput = Object.assign(document.createElement('input'), {
                    type:'radio',
                    className:'usa-radio__input',
                    interpNullValue:interpretNullOptions[option],
                    name:'Interpret Nulls as Zero',
                    id:`interpNullAsZero${interpretNullOptions[option]}`
                })
                interpretNullInput.setAttribute('DescriptionID', 'V3')

                let interpretNullLabel = Object.assign(document.createElement('label'), {
                    innerText:option,
                    classList:'sdvRadioButtonControls usa-radio__label'
                })
                interpretNullLabel.setAttribute('for', `interpNullAsZero${interpretNullOptions[option]}`)

                //Set the Default checked value based on the value in the 'interpnullsaszeroflag' column & the current option being iterated on
                if (attributeRecords['interpnullsaszeroflag'] == true && interpretNullOptions[option] == true) interpretNullInput.checked = true
                if (attributeRecords['interpnullsaszeroflag'] == false && interpretNullOptions[option] == false) interpretNullInput.checked = true

                //Always show the controls, but disable them when interpnullsaszerooptionflag == false
                if (attributeRecords['interpnullsaszerooptionflag'] == false) interpretNullInput.disabled = true

                interpretNullsDiv.appendChild(interpretNullInput)
                interpretNullsDiv.append(interpretNullLabel)
                interpretNullFieldset.append(interpretNullsDiv)
            }

            $("#sdvAdvancedOptionsBody").append(interpretNullFieldset)
            SDVFunctions.populateRatingDescriptions($("#interpNullAsZeroDescText"), response.descriptions.V3)
            $("#interpNullAsZeroDesc").show()
        }
        else{
            $("#interpNullAsZeroDesc").hide()
        }

        //Group 6: Layer Options
        if (attributeRecords['horzlevelattribflag'] == true) {
            //Define variables
            let horzaggMeth = SDVFunctions.getAttributeValue(attributeRecords, 'horzaggmeth');
            let layerOptionMode = SDVFunctions.getAttributeValue(attributeRecords, 'depthqualifiermode');
            let layerOptionsModeFlag = attributeRecords['dqmodeoptionflag'];
            let depthUnits = SDVFunctions.getAttributeValue(attributeRecords, 'layerdepthuom');

            //Create div & label for the entire Layer Options Control
            let layerOptionsFieldSet = Object.assign(document.createElement('fieldset'), {className:'usa-fieldset', id:'layerOptionsDiv'})
            let layerOptionsLegend = Object.assign(document.createElement('legend'), {className:'usa-legend', innerHTML:'Layer Options (Horizon Aggregation Method): '})
            layerOptionsLegend.setAttribute('DescriptionID', 'V4')
            layerOptionsFieldSet.appendChild(layerOptionsLegend)

            //Generate first radio button control for Surface Layer
            let surfaceLayerDiv = Object.assign(document.createElement('div'), {className:'usa-radio'})
            let surfaceLayerLabel = Object.assign(document.createElement('label'), {innerText: 'Surface Layer (Not applicable)', classList:'sdvRadioButtonControls usa-radio__label' })
            surfaceLayerLabel.setAttribute('for', 'surfaceLayerInputId')
            let surfaceLayerInput = Object.assign(document.createElement('input'), {id: 'surfaceLayerInputId', classList: 'sdvRadioButtonControls usa-radio__input layerOptions', type: 'radio',
                name: 'layerOptionControl', value: 'Surface Layer'})
            surfaceLayerInput.setAttribute('tabindex', '0')
            if (layerOptionMode == 'Surface Layer') surfaceLayerInput.checked = true
            surfaceLayerDiv.appendChild(surfaceLayerInput)
            surfaceLayerDiv.appendChild(surfaceLayerLabel)
            layerOptionsFieldSet.append(surfaceLayerDiv)

            //Generate second radio button control for Depth Range
            let depthLayerDiv = Object.assign(document.createElement('div'), {className:'usa-radio'})
            let depthRangeLabel = Object.assign(document.createElement('label'), {innerText: `Depth Range (${horzaggMeth})`, classList:'sdvRadioButtonControls usa-radio__label'})
            depthRangeLabel.setAttribute('for', 'depthRangeInputId')
            let depthRangeInput = Object.assign(document.createElement('input'), {id: 'depthRangeInputId', classList: 'sdvRadioButtonControls usa-radio__input layerOptions',
                type: 'radio', name: 'layerOptionControl', value: 'Depth Range'})
            depthRangeInput.setAttribute('tabindex', '0')
            if (layerOptionMode == 'Depth Range') depthRangeInput.checked = true
            depthLayerDiv.appendChild(depthRangeInput)
            depthLayerDiv.appendChild(depthRangeLabel)
            layerOptionsFieldSet.append(depthLayerDiv)

            //Generate secondary div under Depth Range containing depth inputs and unit of measure radio buttons

            let innerDepthFieldset = Object.assign(document.createElement('fieldset'), {className: 'usa-fieldset', id:'innerDepthFieldset'})
            let innerDepthLegend = Object.assign(document.createElement('legend'), {style: 'display:none;', innerText:'Depth Range (Weighted Average)'})
            innerDepthFieldset.appendChild(innerDepthLegend)

            //Define input/ label for top depth
            let topDepthDiv = document.createElement('div')
            let topDepthLabel = Object.assign(document.createElement('label'), {innerText:'Top Depth', classList: 'usa-label depthRangeLabels'})
            topDepthLabel.setAttribute('for', 'topDepthInputId')
            let topDepthInput = Object.assign(document.createElement('input'), {id: 'topDepthInputId', type:'number', classList: 'usa-input depthRangeInputs'})
            topDepthInput.setAttribute('tabindex', '0')
            if (depthRangeInput.checked == true) {
                topDepthInput.disabled = false
            } else {
                topDepthInput.disabled = true
            }
            topDepthDiv.append(topDepthLabel, topDepthInput)
            //Create and add validation text for top depth input field
            let validationTextTopDepth = document.createElement('p')
            Object.assign(validationTextTopDepth, {
                id: 'validationTextTopDepthId',
                classList: 'validationText',
                style: 'display:none'
            })
            topDepthDiv.appendChild(validationTextTopDepth)
            //Define input/ label for bottom depth
            let bottomDepthDiv = document.createElement('div')
            let bottomDepthLabel = Object.assign(document.createElement('label'), {innerText:'Bottom Depth', className: 'usa-label depthRangeLabels'})
            bottomDepthLabel.setAttribute('for', 'bottomDepthInputId')
            let bottomDepthInput = Object.assign(document.createElement('input'), {id: 'bottomDepthInputId', type:'number', className: 'usa-input depthRangeInputs'})
            bottomDepthInput.setAttribute('tabindex', '0')
            if (depthRangeInput.checked == true) {
                bottomDepthInput.disabled = false
            } else {
                bottomDepthInput.disabled = true
            }
            bottomDepthDiv.append(bottomDepthLabel, bottomDepthInput)
            //Create and add validation text for bottom depth input field
            let validationTextBottomDepth = document.createElement('p')
            Object.assign(validationTextBottomDepth, {
                id: 'validationTextBottomDepthId',
                classList: 'validationText',
                style: 'display:none'
            })
            bottomDepthDiv.appendChild(validationTextBottomDepth)
            //Define input/ label for inches
            let inchesDiv = Object.assign(document.createElement('div'), {className: 'usa-radio'})
            let inchesLabel = Object.assign(document.createElement('label'), {innerText:'Inches', id:'inchesLabel', className:'usa-radio__label'})
            inchesLabel.setAttribute('for', 'inchesInputId')
            let inchesInput = Object.assign(document.createElement('input'), {id: 'inchesInputId', type:'radio', name:'depthRangeUnit',
                classList: 'depthRangeInputs usa-radio__input', value: 'in'})
            //inchesInput.setAttribute('aria-labelledby', 'inchesLabel')
            inchesInput.setAttribute('tabindex', '0')
            if (depthRangeInput.checked == true) {
                inchesInput.disabled = false
            } else {
                inchesInput.disabled = true
            }
            if (depthUnits == 'Inches') inchesInput.checked = true
            inchesDiv.append(inchesInput, inchesLabel)
            //Define input/ label for centimeters
            let centimetersDiv = Object.assign(document.createElement('div'), {className:'usa-radio'})
            let centimetersLabel = Object.assign(document.createElement('label'), {innerText:'Centimeters', id:'centimetersLabel', className:'usa-radio__label'})
            centimetersLabel.setAttribute('for', 'centimetersInputId')
            let centimetersInput = Object.assign(document.createElement('input'), {id: 'centimetersInputId', type:'radio', name:'depthRangeUnit',
                classList: 'depthRangeInputs usa-radio__input', value: 'cm'})
            //centimetersInput.setAttribute('aria-labelledby', 'centimetersLabel')
            centimetersInput.setAttribute('tabindex', '0')
            if (depthRangeInput.checked == true) {
                centimetersInput.disabled = false
            } else {
                centimetersInput.disabled = true
            }
            if (depthUnits == 'Centimeters') centimetersInput.checked = true
            centimetersDiv.append(centimetersInput, centimetersLabel)
            //Append everything to the depthRangeDiv, then to the root layerOptionsDiv
            innerDepthFieldset.append(topDepthDiv, bottomDepthDiv, inchesDiv, centimetersDiv)
            layerOptionsFieldSet.append(innerDepthFieldset)

            //Generate third radio button control for All Layers
            let allLayersDiv = Object.assign(document.createElement('div'), {className:'usa-radio'})
            let allLayersLabel = Object.assign(document.createElement('label'), {innerText: `All Layers (${horzaggMeth})`, classList:'sdvRadioButtonControls usa-radio__label'})
            allLayersLabel.setAttribute('for', 'allLayersInputId')
            let allLayersInput = Object.assign(document.createElement('input'), {id: 'allLayersInputId', classList: 'sdvRadioButtonControls usa-radio__input layerOptions', type: 'radio',
                name: 'layerOptionControl', value: 'All Layers'})
            allLayersInput.setAttribute('tabindex', '0')
            if (layerOptionMode == 'All Layers') allLayersInput.checked = true
            allLayersDiv.appendChild(allLayersInput)
            allLayersDiv.appendChild(allLayersLabel)
            layerOptionsFieldSet.append(allLayersDiv)

            //Disable all Input controls if LayerOptionModeFlag == 0
            if (layerOptionsModeFlag == false) {
                let inputs = layerOptionsFieldSet.getElementsByTagName('input');
                for (let i = 0; i < inputs.length; i++) {
                    inputs[i].disabled = true;
                }
            }

            if (layerOptionMode == 'Depth Range'){
                $("#requiredOptionsBody").append(layerOptionsFieldSet)
            }
            else{
                $("#sdvAdvancedOptionsBody").append(layerOptionsFieldSet)
            }
            SDVFunctions.populateRatingDescriptions($("#layerOptionsDescText"), response.descriptions.V4)
            $("#layerOptionsDesc").show()
        }
        else{
            $("#layerOptionsDesc").hide()
        }

        //Group 7: Month Range
        if (attributeRecords['cmonthlevelattribflag'] == true) {
            //Define variables
            let beginningMonth = SDVFunctions.getAttributeValue(attributeRecords, 'beginningmonth');
            let endingMonth = SDVFunctions.getAttributeValue(attributeRecords, 'endingmonth');
            let months = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December']

            //Create outer div, beginning/ ending Month Labels and Dropdowns for the Month Range Control
            let monthRangeDiv = Object.assign(document.createElement('div'), {id: 'monthRangeDiv'})
            monthRangeDiv.setAttribute('DescriptionID', 'V5')
            let beginningMonthLabel = Object.assign(document.createElement('label'), {className: 'usa-label', innerText: 'Beginning Month:', htmlFor: 'beginningMonthDropdown'})
            let beginningMonthDropdown = Object.assign(document.createElement('select'), {className: 'usa-select', id: 'beginningMonthDropdown', name: 'beginningMonthOptions'})
            let endingMonthLabel = Object.assign(document.createElement('label'), {className: 'usa-label',innerText: 'Ending Month:', htmlFor: 'endingMonthDropdown'})
            let endingMonthDropdown = Object.assign(document.createElement('select'), {className: 'usa-select',id: 'endingMonthDropdown', name: 'endingMonthOptions'})

            //Generate control for Beginning & Ending Month & append month options
            for (const month in months) {
                let beginningMonthOption = Object.assign(document.createElement('option'), {id: `beginningMonthOption${months[month]}`, type: 'option',
                    name: 'monthRangeControl', value: `${months[month]}`, innerText: `${months[month]}`})
                let endingMonthOption = Object.assign(document.createElement('option'), {id: `endingMonthOption${months[month]}`, type: 'option',
                    name: 'monthRangeControl', value: `${months[month]}`, innerText: `${months[month]}`})

                //set default values for both beginning and ending month
                if (months[month] == beginningMonth) beginningMonthOption.setAttribute('selected', 'selected')
                if (months[month] == endingMonth) endingMonthOption.setAttribute('selected', 'selected')

                //append option to dropdown
                beginningMonthDropdown.append(beginningMonthOption)
                endingMonthDropdown.append(endingMonthOption)
            }

            //Append labels and dropdowns to the MonthRangeDiv, then append it to the root ratingOptionsContainer
            monthRangeDiv.append(beginningMonthLabel, beginningMonthDropdown, endingMonthLabel, endingMonthDropdown)
            $("#sdvAdvancedOptionsBody").append(monthRangeDiv)

            // Disable both beginning and ending month dropdowns when the monthrangeoptionflag is false
            if (attributeRecords['monthrangeoptionflag'] == false){
                beginningMonthDropdown.disabled = true
                endingMonthDropdown.disabled = true
            }
            SDVFunctions.populateRatingDescriptions($("#monthRagneDescText"), response.descriptions.V5)
            $("#monthRangeDesc").show()
        }
        else{
            $("#monthRangeDesc").hide()
        }
        //If the ratingOptionsContainer does not already have a listener, create one. This prevents multiple instances of the same listener from being created
        if(ratingOptionsContainer.getAttribute('hasListener') !== "true"){
            ratingOptionsContainer.setAttribute('hasListener', true)
            ratingOptionsContainer.addEventListener('change', async function(e){
                SDVFunctions.checkValidations(e)
            })
        }
        if($("#requiredOptionsBody").is(":empty")){
            $("#requiredOptionsBody").html('<label for="sdvRequiredOptionsContainer">There are no required options for this rating</label>')
        }
        $("#sdvRequiredOptionsContainer, #sdvAdvancedOptionsContainer").show()
    }

    /**This function takes in a list and a key, then returns the key's value.*/
    static getAttributeValue(list, key) {
        if (typeof(key) == 'string') {
            if(list[key] != null) {
                return list[key].toString().trim();
            }
            else {
                return ''
            }
        }
        else {
            throw new TypeError('Incorrect datatype passed in.')
        }
    }

    /**This function performs a series of checks to determine if the View Data button should be enabled or disabled */
    static checkEnableViewData(){
        /*
            If sdvRatingOptions div is not displayed OR
            If sdvRatingOptions div is empty OR
            If validation text is displayed OR
            If Depth Range is selected AND
                No values are provided for top OR bottom OR
                A unit of measure is not selected OR
            If a primary basic option is available AND not selected
            If a secondary basic option is available AND not selected:

            Disable the View Data button.
        */

        (
            ($("#sdvRatingOptions").is(":visible") === false ||
            $("#sdvRatingOptions").is(":empty") ||
            $(".validationText").is(":visible") === true ||
            ($("input:radio.layerOptions:checked").val() === "Depth Range" &&
                (($("#topDepthInputId").val() === '' || $("#bottomDepthInputId").val() === '') ||
                (!$("#inchesInputId").is(":checked") && !$("#centimetersInputId").is(":checked")))
            ) ||
            ($("#comboBoxInputFieldId").is(":visible") && $("#comboBoxInputFieldId").val() === "") ||
            (($("secondaryConstraintDropdownId").is(":visible") && $("#secondaryConstraintDropdownId").val() === "") &&
                ($("#secondaryOptionTextId").is(":visible") && $("#secondaryOptionTextId").val() === "")
            ))
            ? viewDataBtn.disabled = true : viewDataBtn.disabled = false
        )
    }

    /**Save a bit of time by checking to see if the rating option description has been written to yet. If it has, do nothing.
     * ratingObj MUST BE A Jquery object.
     */
    static populateRatingDescriptions(ratingObj, ratingDesc){
        if(ratingObj.html() == ""){
            ratingObj.html(ratingDesc)
        }
    }

    /**Validation checks for SDV rating options*/
    static checkValidations(e) {
        //Group 6: Layer Options Validations
        //Get invalid message divs
        const invalidTextTopDepthDiv = document.getElementById('validationTextTopDepthId')
        const invalidTextBottomDepthDiv = document.getElementById('validationTextBottomDepthId')

        //Get layer options input field components
        const depthRangeInput = document.getElementById('depthRangeInputId')

        const topDepthInput = document.getElementById('topDepthInputId')
        const bottomDepthInput = document.getElementById('bottomDepthInputId')
        const inchesInput = document.getElementById('inchesInputId')
        const centimetersInput = document.getElementById('centimetersInputId')
        //Enable depth range input fields if "Depth Range" is selected. Disable if "Surface Layer" or "All Layers" is selected.
        if (e.target.id == 'surfaceLayerInputId' || e.target.id == 'depthRangeInputId' || e.target.id == 'allLayersInputId') {
            if (depthRangeInput.checked == true) {
                topDepthInput.disabled = false
                bottomDepthInput.disabled = false
                inchesInput.disabled = false
                centimetersInput.disabled = false
            } else {
                //surfaceLayerInput or allLayersInput is selected
                topDepthInput.value = ''
                bottomDepthInput.value = ''
                topDepthInput.disabled = true
                bottomDepthInput.disabled = true
                inchesInput.disabled = true
                centimetersInput.disabled = true
                invalidTextTopDepthDiv.style.display = 'none'
                if (topDepthInput.classList.contains('invalidIcon')) {
                    topDepthInput.classList.remove('invalidIcon')
                }
                invalidTextBottomDepthDiv.style.display = 'none'
                if (bottomDepthInput.classList.contains('invalidIcon')) {
                    bottomDepthInput.classList.remove('invalidIcon')
                }
            }
        }

        //Depth range inputs - top & bottom depth input fields validations (Group 6)
        if (e.target.id == 'topDepthInputId' || e.target.id == 'bottomDepthInputId') {
            //If there's no input value, show error and exit function
            if (! e.target.value) {
                if (e.target.id == 'topDepthInputId') {
                    e.target.classList.add('invalidIcon')
                    invalidTextTopDepthDiv.innerHTML = "Integer required between 0 and 9999, inclusive"
                    invalidTextTopDepthDiv.style.display = 'block'
                    return;
                } else if (e.target.id == 'bottomDepthInputId') {
                    e.target.classList.add('invalidIcon')
                    invalidTextBottomDepthDiv.innerHTML = "Integer required between 0 and 9999, inclusive"
                    invalidTextBottomDepthDiv.style.display = 'block'
                    return;
                }
            }

            let topDepthInputStr, topDepthInputNum, bottomDepthInputStr, bottomDepthInputNum;

            let isTopDepthInt = true
            let isTopDepthWithinRange = true
            let isBottomDepthInt = true
            let isBottomDepthWithinRange = true
            let isTopLessThanBottom = true

            //Set input field values (coming in as type str)
            topDepthInputStr = topDepthInput.value
            bottomDepthInputStr = bottomDepthInput.value

            //Parse input value strings and return as integers
            topDepthInputNum = parseInt(topDepthInputStr)
            bottomDepthInputNum = parseInt(bottomDepthInputStr)

            //Check for integer inputs only (decimals or anything else will throw an error)
            isTopDepthInt = (/^[0-9]+$/.test(topDepthInputStr)) ? true : false
            isBottomDepthInt = (/^[0-9]+$/.test(bottomDepthInputStr)) ? true : false

            //Check that inputs are within 0 and 9999, inclusive
            isTopDepthWithinRange = (topDepthInputNum >= 0 && topDepthInputNum <= 9999) ? true : false
            isBottomDepthWithinRange = (bottomDepthInputNum >= 0 && bottomDepthInputNum <= 9999) ? true : false

            //Check if top depth input is < bottom depth input
            if (topDepthInputStr && bottomDepthInputStr && (topDepthInputNum >= bottomDepthInputNum)) {
                isTopLessThanBottom = false
            } else {
                isTopLessThanBottom = true
            }

            //Check top depth. Display or remove invalid message and styling accordingly
            if (isTopDepthInt && isTopDepthWithinRange && isTopLessThanBottom) {
                //Top depth - all valid
                invalidTextTopDepthDiv.style.display = 'none'
                if (topDepthInput.classList.contains('invalidIcon')) {
                    topDepthInput.classList.remove('invalidIcon')
                }
            } else if (!isTopDepthInt || !isTopDepthWithinRange) {
                //Top depth is not an int or is out of num range
                if (e.target.id == 'topDepthInputId') {
                    topDepthInput.classList.add('invalidIcon')
                    invalidTextTopDepthDiv.innerHTML = "Integer required between 0 and 9999, inclusive"
                    invalidTextTopDepthDiv.style.display = 'block'
                }
            } else if (!isTopLessThanBottom) {
                //Top depth value is > bottom depth value
                topDepthInput.classList.add('invalidIcon')
                invalidTextTopDepthDiv.innerHTML = "Top depth value must be less than bottom depth value"
                invalidTextTopDepthDiv.style.display = 'block'
                bottomDepthInput.classList.add('invalidIcon')
                invalidTextBottomDepthDiv.innerHTML = "Top depth value must be less than bottom depth value"
                invalidTextBottomDepthDiv.style.display = 'block'
            }

            //Check bottom depth. Display or remove invalid message and styling accordingly
            if (isBottomDepthInt && isBottomDepthWithinRange && isTopLessThanBottom ) {
                //Bottom depth - all valid
                invalidTextBottomDepthDiv.style.display = 'none'
                if (bottomDepthInput.classList.contains('invalidIcon')) {
                    bottomDepthInput.classList.remove('invalidIcon')
                }
            } else if (!isBottomDepthInt || !isBottomDepthWithinRange) {
                //Bottom depth is not an int or is out of num range
                if (e.target.id == 'bottomDepthInputId') {
                    bottomDepthInput.classList.add('invalidIcon')
                    invalidTextBottomDepthDiv.innerHTML = "Integer required between 0 and 9999, inclusive"
                    invalidTextBottomDepthDiv.style.display = 'block'
                }
            } else if (!isTopLessThanBottom) {
                //Top depth value is > bottom depth value
                bottomDepthInput.classList.add('invalidIcon')
                invalidTextTopDepthDiv.innerHTML = "Top depth value must be less than bottom depth value"
                invalidTextTopDepthDiv.style.display = 'block'
                bottomDepthInput.classList.add('invalidIcon')
                invalidTextBottomDepthDiv.innerHTML = "Top depth value must be less than bottom depth value"
                invalidTextBottomDepthDiv.style.display = 'block'
            }
        }


        //Group 3: Component Percent Cutoff Validations
        if (e.target.id == 'compPercentCutoffId') {
            const inputVal = e.target.value
            const invalidTextDiv = document.getElementById('validationTextId')
            //e.target is not a required field, input box can be left empty/blank
            if (!inputVal) {    //Exit function
                invalidTextDiv.style.display = 'none'
                if (e.target.classList.contains('invalidIcon')) {
                    e.target.classList.remove('invalidIcon')
                }
                SDVFunctions.checkEnableViewData()
                return;
            }
            //Check if input is integer only between 0 and 100, inclusive
            if (!(/^[0-9]+$/.test(inputVal)) || inputVal < 0 || inputVal > 100) {
                e.target.classList.add('invalidIcon')
                invalidTextDiv.innerHTML = 'Value must be an integer between 0 and 100, inclusive'
                invalidTextDiv.style.display = 'block'
            //All validation checks pass!
            } else {
                invalidTextDiv.style.display = 'none'
                if (e.target.classList.contains('invalidIcon')) {
                    e.target.classList.remove('invalidIcon')
                }
            }
        }
        SDVFunctions.checkEnableViewData()
    }
    static buildRatingTable(tableObj){
        for(const soil in tableObj.data){
            const row = document.createElement('tr')
            for(const cell in tableObj.data[soil]){
                const td = document.createElement('td')
                td.innerText = tableObj.data[soil][cell]
                row.appendChild(td)
            }
            tableObj.tbody.appendChild(row)
        }
    }

    static async generateAggregation(){
        let aggregationParameters = new sdvAggregationParams()
        document.getElementById('ratingTableContainer').innerHTML = ""
        const sdvLoadingScreen = new sdvLoadingDisplay(document.getElementById("homePageContainer") ,document.getElementById("sdvLoadingScreen"),
                    document.getElementById("sdvRatingResultsPage"), document.getElementById("sdvRatingHeading"), document.getElementById("sdvLoadingBar"),
                    document.getElementById("sdvTimerCount"), document.getElementById("sdvLoadingButton"), document.getElementById('viewRatingResults'),
                    document.getElementById("sdvLoadingMessage"))
        sdvLoadingScreen.startLoadingScreen("Generating rating", "Cancel")

        // The Cancel button stays on the loading screen while the rating runs, and stops it.
        let ratingJobId = null
        let ratingCancelRequested = false
        const cancelButton = document.getElementById("sdvLoadingButton")
        cancelButton.parentElement.style.textAlign = "center"
        cancelButton.style.display = "block"
        cancelButton.style.margin = "0.75rem auto 0"
        cancelButton.onclick = async () => {
            ratingCancelRequested = true
            cancelButton.disabled = true
            cancelButton.innerText = "Cancelling..."
            if (ratingJobId) {
                await SDVFunctions.cancelAggregationJob(ratingJobId)
            }
        }

        let genAggrRequest = {'request': Constants.startAggregationRequest, 'database': Constants.GlobalVariables.databasePath, 'aggregationparameters': aggregationParameters, 'aggregationrules': SDVFunctions.aggregationRuleResponse}
        const startResponse = await sendRequest(genAggrRequest)
        let response = null
        if (startResponse && startResponse.status) {
            ratingJobId = startResponse.jobid
            if (ratingCancelRequested) {
                await SDVFunctions.cancelAggregationJob(ratingJobId)
            }
            // Poll until the rating finishes or is cancelled.
            while (true) {
                await SDVFunctions.waitMilliseconds(1000)
                const state = await SDVFunctions.aggregationJobProgress(ratingJobId)
                if (!state || !state.status || state.jobstatus !== "running") {
                    response = state?.result ?? null
                    break
                }
            }
        } else {
            response = startResponse
        }

        // Give the button back to closing the screen once the rating is over.
        cancelButton.onclick = () => { sdvLoadingScreen.closeLoadingScreen() }
        cancelButton.disabled = false
        if (response && response.cancelled) {
            sdvLoadingScreen.finishLoading("Rating cancelled", "Return to Soil Data Viewer", "bg-danger", "The rating was cancelled. No rating table was written.")
            return
        }
        if(response && response.status && showSdvResultsFlag){
            let ratingTable = new Table("ratingTable", ratingTableHeaders, response.frame, "ratingTableContainer")
            ratingTable.buildTable()
            ratingTable.buildTableHeader()
            ratingTable.table.appendChild(ratingTable.tbody)
            ratingTable.tbody.setAttribute("id", "ratingTbody")
            SDVFunctions.buildRatingTable(ratingTable)
            $("#sdvRatingResultsName").text(aggregationParameters["attributename"])
        }
        if(!response || !response.status){
            //If the response does not come back or the rating fails.
            // Name the rating the same way the success title does, e.g. "Roadfill Source - Dominant Component".
            const methodLabels = {
                "dominant condition": "Dominant Condition",
                "dominant component": "Dominant Component",
                "weighted average": "Weighted Average",
                "most limiting": "Most Limiting",
                "least limiting": "Least Limiting",
                "minimum or maximum": "Min/Max",
                "percent present": "Percent Present",
                "no aggregation necessary": "No Aggregation"
            }
            const methodLabel = methodLabels[aggregationParameters.aggregationmethod] ?? (aggregationParameters.aggregationmethod ?? "")
            const ratingLabel = [aggregationParameters.attributename, methodLabel].filter(Boolean).join(" - ")
            const failureTitle = ratingLabel ? `${ratingLabel} failed to generate` : "Rating failed to generate"
            sdvLoadingScreen.finishLoading(failureTitle, "Return to Soil Data Viewer", "bg-danger", response?.errormessage ? response.errormessage : "An unknown error occured while trying to generate the rating")
        }
        else{
            sdvLoadingScreen.finishLoading(
                `${response.ratingname} successfully generated`,
                "Return to Soil Data Viewer",
                "bg-success",
                response.message,
                response.tablename,
                response.ratingname,
                response.mapsdirectory,
                response.databasepath,
                response.ratingcolumn,
                response.pctcolumn,
                response.layerkinds ?? [],
                response.inputcellsize ?? null
            )
        }
    }

    /**Starts one background export job for the selected file types. Returns the job id to poll with exportJobProgress. */
    static async startExportJob(tableName, databasePath, filetypes, cellSize = null, ratingName = null){
        const startRequest = {'request': Constants.startExportRequest, 'database': databasePath, 'tablename': tableName, 'filetypes': filetypes, 'savelocation': '', 'cellsize': cellSize, 'ratingname': ratingName}
        return await sendRequest(startRequest)
    }
    /**Returns the status and progress (0 to 1) of an export job. When the job has finished, the result is included. */
    static async exportJobProgress(jobId){
        return await sendRequest({'request': Constants.exportProgressRequest, 'jobid': jobId})
    }

    /**Asks a running export to stop. */
    static async cancelExportJob(jobId){
        return await sendRequest({'request': Constants.cancelExportRequest, 'jobid': jobId})
    }

    /**Returns the status of a rating job. When it has finished, the result is included. */
    static async aggregationJobProgress(jobId){
        return await sendRequest({'request': Constants.aggregationProgressRequest, 'jobid': jobId})
    }

    /**Asks a running rating to stop. It stops before its table is written. */
    static async cancelAggregationJob(jobId){
        return await sendRequest({'request': Constants.cancelAggregationRequest, 'jobid': jobId})
    }

    static waitMilliseconds(milliseconds){
        return new Promise((resolve) => setTimeout(resolve, milliseconds))
    }

    /**
     * Shows a full-screen panel that blocks the page while files are created. It has the same look as the
     * SDV status view: a heading, an elapsed time, a progress bar, and a Cancel button. Returns helpers to update and close it.
     */
    static showExportOverlay(){
        const overlay = document.createElement("div")
        overlay.id = "sdvExportOverlay"
        overlay.setAttribute("role", "dialog")
        overlay.setAttribute("aria-modal", "true")
        overlay.setAttribute("aria-labelledby", "sdvExportOverlayTitle")
        Object.assign(overlay.style, {
            position: "fixed", top: "0", right: "0", bottom: "0", left: "0",
            backgroundColor: "rgba(27, 27, 27, 0.55)", zIndex: "10000",
            display: "flex", alignItems: "center", justifyContent: "center"
        })
        overlay.innerHTML = `
            <div style="background-color:#ffffff;padding:1.5rem 2rem;width:min(36rem, 90vw);font-family:inherit;text-align:center;color:#1b1b1b;">
                <h2 id="sdvExportOverlayTitle" style="font-size:1.5rem;font-weight:700;margin:0 0 0.75rem;">Creating files</h2>
                <p id="sdvExportOverlayLabel" style="font-size:1rem;margin:0 0 0.5rem;"></p>
                <p style="font-size:1rem;margin:0 0 1rem;">Elapsed Time: <span id="sdvExportOverlayTimer">00:00:00</span></p>
                <div style="background-color:#dfe1e2;height:1rem;border-radius:0.2rem;overflow:hidden;">
                    <div id="sdvExportOverlayBar" class="progress-bar progress-bar-striped progress-bar-animated"
                        style="height:100%;width:0%;background-color:#1b8457;transition:width 0.5s;"></div>
                </div>
                <p id="sdvExportOverlayPercent" style="font-size:1rem;margin:0.5rem 0 1rem;">Working...</p>
                <button id="sdvExportOverlayCancel" type="button" class="usa-button usa-button--secondary">Cancel</button>
            </div>`
        document.body.appendChild(overlay)

        const formatElapsed = (milliseconds) => {
            const totalSeconds = Math.floor(milliseconds / 1000)
            const hours = String(Math.floor(totalSeconds / 3600)).padStart(2, "0")
            const minutes = String(Math.floor((totalSeconds % 3600) / 60)).padStart(2, "0")
            const seconds = String(totalSeconds % 60).padStart(2, "0")
            return `${hours}:${minutes}:${seconds}`
        }
        const startedAt = Date.now()
        const timerElement = overlay.querySelector("#sdvExportOverlayTimer")
        const clock = setInterval(() => { timerElement.textContent = formatElapsed(Date.now() - startedAt) }, 1000)
        const bar = overlay.querySelector("#sdvExportOverlayBar")
        const percentText = overlay.querySelector("#sdvExportOverlayPercent")

        return {
            overlay: overlay,
            cancelButton: overlay.querySelector("#sdvExportOverlayCancel"),
            setLabel(text){ overlay.querySelector("#sdvExportOverlayLabel").textContent = text },
            setProgress(fraction){
                if (fraction > 0) {
                    const percent = Math.min(100, Math.round(fraction * 100))
                    bar.style.width = `${percent}%`
                    percentText.textContent = `${percent}% complete`
                } else {
                    bar.style.width = "100%"
                    bar.style.opacity = "0.4"
                    percentText.textContent = "Working..."
                }
            },
            close(){
                clearInterval(clock)
                overlay.remove()
            }
        }
    }
    //This is a function that will need to be further worked on at a later point in time.
    static sortRating(tableName, column){
        let response = fetch(url, {
            method: 'POST',
            headers: {'Content-Type' : 'application/json'},
            body: JSON.stringify({
                'request': 'sortratingtable'
                ,'database': Constants.GlobalVariables.databasePath
                ,'table': tableName
                ,'column': column
            })
        }).catch((error) => {
            console.error("Error:", error)
            echo("Unable to connect to server.")
        })
        ratingTable.tbody.innerHTML = ""
        ratingTable.data = response.frame
        SDVFunctions.buildRatingTable(ratingTable)
    }

}

// This class contains all the necessary pieces to create a progress screen for either the import or delete actions
export class ProgressDisplay {
    constructor() {
        this.progressBarSuccess = document.getElementById('progressBarSuccess')
        this.progressBarFail = document.getElementById('progressBarFail')
        this.progressTitle = document.getElementById('progressTitle')
        this.progressCounterMessage = document.getElementById('progressCounterMessage')
        this.progressListButtonText = document.getElementById('progressListButtonText')
        this.progressText = document.getElementById("progressText")
        this.progressContainer = document.getElementById("progressScreenContainer")
        this.progressList = document.getElementById("progressList")
        this.closeProgressModal = document.getElementById("closeProgressModal")
        this.progressListButton = document.getElementById("progressListButton")
        this.stopProgressButton = document.getElementById("stopProgress")
        this.errorDiv = document.getElementById("progressErrorDiv")
        this.toggleErrovDiv = document.getElementById("toggleProgressErrorDiv")
        this.timerDisplay = document.getElementById("timerCount")
        this.timerInterval = null
    }

    progressScreenSetup(subfolders, action) {
        //Reset the display for loaded message and loading screen
        this.progressContainer.removeAttribute("style")
        this.stopProgressButton.removeAttribute("style")
        this.closeProgressModal.setAttribute("style", "display:none;")
        this.progressListButton.setAttribute("style", "display:none;")
        this.progressList.classList.remove("show")
        this.progressList.innerHTML = ""
        //Reset loading bar
        this.progressBarSuccess.classList.remove('bg-info')
        this.progressBarSuccess.setAttribute('style', 'width:2%')
        this.progressBarSuccess.setAttribute('aria-valuenow', '0')
        this.progressBarSuccess.setAttribute('aria-valuemax', `${subfolders.length}`)
        this.progressBarSuccess.classList.add("progress-bar-animated", "progress-bar-striped")
        this.progressBarSuccess.classList.remove("bg-danger", "bg-success")
        //Reset failed loading bar
        this.progressBarFail.setAttribute('style', 'width:0%')
        this.progressBarFail.setAttribute('aria-valuenow', '0')
        this.progressBarFail.setAttribute('aria-valuemax', `${subfolders.length}`)
        this.progressBarFail.classList.add("progress-bar-animated")
        //Reset Error messages
        this.errorDiv.innerHTML = ""
        this.toggleErrovDiv.setAttribute("style", "display:none;")
        this.errorDiv.classList.remove("show")
        //Set the StopProgress buttons onClick function to include the action (either 'import' or 'delete')
        this.stopProgressButton.setAttribute("onClick", `stoppingProgress('${action}')`)
        //Set Progress Screen Image
        if (action == 'import') {
            document.getElementById('progressImgImport').removeAttribute('hidden')
            document.getElementById('progressImgDelete').setAttribute('hidden', '')
        } else {
            document.getElementById('progressImgDelete').removeAttribute('hidden')
            document.getElementById('progressImgImport').setAttribute('hidden', '')
        }
    }

    startTimer(element){
        element.innerHTML = "00:00:00"
        const startTime = Date.now()

        if (this.timerInterval !== null) {
            clearInterval(this.timerInterval)
        }

        this.timerInterval = setInterval(function(){
            element.innerHTML = formatTime(Date.now() - startTime)
        }, 1000)
    }

    stopTimer() {
        if (this.timerInterval !== null) {
            clearInterval(this.timerInterval)
            this.timerInterval = null
        }
    }

    /**Halts the loading style and change bar to green. Only applies to the success bar. */
    stopProgressBarSuccess(){
        this.progressBarSuccess.classList.remove("progress-bar-animated", "progress-bar-striped")
        this.progressBarSuccess.classList.add("bg-success")
    }

    /**Halts the loading style and change bar to green. Only applies to the success bar.*/
    stopProgressBarFail(){
        this.progressBarSuccess.classList.remove("progress-bar-animated", "progress-bar-striped")
        this.progressBarSuccess.classList.add("bg-danger")
    }
}

export class sdvLoadingDisplay extends ProgressDisplay{
    /**Pass native js objects as parameters. CLASS FUNCTIONS WILL NOT WORK WITH JQUERY */
    constructor(backgroundScreen, parentDiv, resultsPage, header, loadingBar, timerDisplay, button, displayRatingResultsBtn, message){
        super()
        this.backgroundScreen = backgroundScreen
        this.parentDiv = parentDiv
        this.resultsPage = resultsPage
        this.header = header
        this.loadingBar = loadingBar
        this.timerDisplay = timerDisplay
        this.button = button
        this.displayRatingResultsBtn = displayRatingResultsBtn
        this.message = message
	this.button.onclick = () => {this.closeLoadingScreen()}


    }

    createOutputIcons(ariaLabel = "GIS layers and rating table") {
        const outputIcons = document.createElement("div")
        outputIcons.id = "sdvRatingOutputIcons"
        outputIcons.setAttribute("aria-label", ariaLabel)

        Object.assign(outputIcons.style, {
            alignItems: "center",
            display: "flex",
            gap: "1rem",
            justifyContent: "center",
            margin: "0 auto 1rem"
        })

        // GIS layer-stack and rating-table icons. Inline SVG avoids adding
        // another external image dependency.
        outputIcons.innerHTML = `
            <svg aria-hidden="true" viewBox="0 0 64 64"
                style="height:4.25rem;width:4.25rem;">
                <path d="M8 18L32 7l24 11-24 11z"
                    fill="#e7f4e4" stroke="#4a545e" stroke-width="2.5"
                    stroke-linejoin="round"/>
                <path d="M8 29l24 11 24-11"
                    fill="none" stroke="#4a545e" stroke-width="2.5"
                    stroke-linecap="round" stroke-linejoin="round"/>
                <path d="M8 40l24 11 24-11"
                    fill="none" stroke="#4a545e" stroke-width="2.5"
                    stroke-linecap="round" stroke-linejoin="round"/>
                <path d="M21 18l7-3 7 3 8-4"
                    fill="none" stroke="#00a91c" stroke-width="3.5"
                    stroke-linecap="round" stroke-linejoin="round"/>
                <circle cx="21" cy="18" r="2.5" fill="#00a91c"/>
                <circle cx="43" cy="14" r="2.5" fill="#00a91c"/>
            </svg>

            <svg aria-hidden="true" viewBox="0 0 64 64"
                style="height:4.25rem;width:4.25rem;">
                <rect x="7" y="9" width="50" height="46" rx="2"
                    fill="#e7f4e4" stroke="#4a545e" stroke-width="3"/>
                <path d="M7 22h50M7 35h50M7 47h50M24 9v46M42 9v46"
                    fill="none" stroke="#4a545e" stroke-width="3"/>
                <circle cx="49" cy="49" r="11"
                    fill="#b7f5bd" stroke="#4a545e" stroke-width="2"/>
                <path d="M44 49l3 3 6-7"
                    fill="none" stroke="#008817" stroke-linecap="round"
                    stroke-linejoin="round" stroke-width="3"/>
            </svg>
        `

        return outputIcons
    }

    startLoadingScreen(headerText, mainBtnText) {
        // Clear completion-only content from any previous rating before the
        // current request starts. The output icons, generated locations, and
        // output-information accordion must not appear while processing.
        for (const id of [
            "sdvRatingOutputIcons",
            "sdvRatingLocations",
            "sdvRatingAccordion"
        ]) {
            const oldElement = document.getElementById(id)
            if (oldElement) {
                oldElement.remove()
            }
        }

        this.parentDiv.setAttribute('aria-hidden', 'false')
        document.getElementById("sdvAdvancedOutputsBlock")?.remove()
        this.header.innerText = headerText
        Object.assign(this.header.style, {
            background: "none",
            border: "0",
            boxShadow: "none",
            outline: "0",
            fontFamily: "inherit",
            fontSize: "1rem",
            fontWeight: "400",
            lineHeight: "1.4",
            textAlign: "center",
            margin: "0.75rem auto 1.25rem",
            width: "100%"
        })
        this.button.innerText = mainBtnText
        this.button.style.display = "none"
        this.message.innerText = ""

        const proseContainer = this.loadingBar.parentElement
        const timerContainer = this.timerDisplay.parentElement
        if (proseContainer && timerContainer) {
            proseContainer.insertBefore(timerContainer, this.loadingBar)
            Object.assign(proseContainer.style, {
                textAlign: "center",
                width: "100%"
            })
            const outputIcons = this.createOutputIcons(
                "GIS layers and rating table are being generated"
            )
            proseContainer.insertBefore(outputIcons, timerContainer)
            Object.assign(timerContainer.style, {
                alignItems: "center",
                display: "flex",
                flexDirection: "row",
                fontFamily: "inherit",
                fontSize: "1rem",
                fontWeight: "400",
                gap: "0.35rem",
                justifyContent: "center",
                lineHeight: "1.4",
                margin: "0 auto 1.5rem",
                textAlign: "center",
                width: "100%"
            })

            const timerLabel = timerContainer.querySelector("p")
            if (timerLabel) {
                Object.assign(timerLabel.style, {
                    display: "inline-block",
                    flex: "0 0 auto",
                    margin: "0",
                    textAlign: "center",
                    width: "auto"
                })
            }
            Object.assign(this.timerDisplay.style, {
                display: "inline-block",
                flex: "0 0 auto",
                margin: "0",
                textAlign: "center",
                width: "auto"
            })
        }

        this.loadingBar.setAttribute(
            "class",
            "progress-bar progress-bar-striped progress-bar-animated"
        )
        this.loadingBar.innerHTML = ""

        // Start at the completed width to prevent a stretch-and-snap effect.
        Object.assign(this.loadingBar.style, {
            borderRadius: "0.2rem",
            height: "1rem",
            margin: "0 auto",
            transition: "none",
            width: "82%"
        })

        this.startTimer(this.timerDisplay)
        $(`#${this.parentDiv.id}`).show()
        this.header.focus()
        $(`#${this.backgroundScreen.id}`).hide()
    }
    finishLoading(
        headerText,
        mainBtnText,
        colorClass,
        message,
        tableName = "",
        ratingName = "",
        mapsDirectory = "",
        databasePath = "",
        ratingColumn = "",
        pctColumn = "",
        layerKinds = [],
        inputCellSize = null
    ) {
        this.stopTimer()
        const escapeHtml = (text) => String(text ?? "").replace(/[&<>"']/g, (char) => (
            { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[char]
        ))

        this.header.innerText = headerText
        this.button.innerText = mainBtnText
        this.button.style.display = "block"

        this.parentDiv.style.fontFamily = "inherit"
        this.parentDiv.style.textAlign = "center"

        Object.assign(this.header.style, {
            fontFamily: "inherit",
            fontSize: "1.5rem",
            fontWeight: "700",
            lineHeight: "1.3",
            margin: "0.75rem auto 1.25rem",
            textAlign: "center"
        })

        // Show the message only when there is one (for example, an error reason).
        this.message.innerText = message || ""
        this.message.style.display = message ? "block" : "none"

        // Remove elements created by a previous completed rating.
        for (const id of [
            "sdvRatingOutputIcons",
            "sdvRatingLocations",
            "sdvRatingAccordion"
        ]) {
            const oldElement = document.getElementById(id)
            if (oldElement) {
                oldElement.remove()
            }
        }

        const proseContainer = this.loadingBar.parentElement
        const timerContainer = this.timerDisplay.parentElement

        if (proseContainer && timerContainer) {
            /*
             * The source HTML places the timer after the bar. Move the actual
             * timer node before the bar inside the existing usa-prose block.
             */
            proseContainer.insertBefore(timerContainer, this.loadingBar)

            // Recreate the same icons for the successful completion view.
            if (ratingName) {
                const outputIcons = this.createOutputIcons(
                    "GIS layers and rating table created"
                )
                proseContainer.insertBefore(outputIcons, timerContainer)
            }

            Object.assign(timerContainer.style, {
                alignItems: "center",
                display: "flex",
                flexDirection: "row",
                fontFamily: "inherit",
                fontSize: "1rem",
                fontWeight: "400",
                gap: "0.35rem",
                justifyContent: "center",
                lineHeight: "1.4",
                margin: "0 auto 1.5rem",
                textAlign: "center",
                width: "100%"
            })

            const timerLabel = timerContainer.querySelector("p")
            if (timerLabel) {
                Object.assign(timerLabel.style, {
                    display: "inline-block",
                    flex: "0 0 auto",
                    margin: "0",
                    textAlign: "center",
                    width: "auto"
                })
            }
            Object.assign(this.timerDisplay.style, {
                display: "inline-block",
                flex: "0 0 auto",
                margin: "0",
                textAlign: "center",
                width: "auto"
            })
        }

        // Freeze the final progress-bar appearance before changing classes.
        this.loadingBar.style.transition = "none"
        this.loadingBar.classList.remove(
            "progress-bar-striped",
            "progress-bar-animated",
            "bg-danger",
            "bg-success"
        )
        this.loadingBar.classList.add(colorClass)
        this.loadingBar.innerHTML = ""

        Object.assign(this.loadingBar.style, {
            borderRadius: "0.2rem",
            height: "1rem",
            margin: "0 auto",
            transition: "none",
            width: "82%"
        })

        if (ratingName) {
            const locations = document.createElement("div")
            locations.id = "sdvRatingLocations"

            Object.assign(locations.style, {
                fontFamily: "inherit",
                fontSize: "1rem",
                lineHeight: "1.4",
                margin: "0.75rem auto 1.5rem",
                textAlign: "center",
                width: "90%"
            })

            // Only describe layer files that were actually written.
            const hasArcgisLayers = layerKinds.includes("arcgis-vector") || layerKinds.includes("arcgis-raster")
            const hasQgisLayers = layerKinds.includes("qgis-vector")
            const hasLayers = hasArcgisLayers || hasQgisLayers
            const arcgisItems = [
                layerKinds.includes("arcgis-vector") ? "Open the generated <strong>.lyrx</strong> vector file in ArcGIS Pro." : null,
                layerKinds.includes("arcgis-raster") ? "Open the generated <strong>.lyrx</strong> raster file in ArcGIS Pro." : null
            ].filter(Boolean)
            const qgisItems = hasQgisLayers ? ["Open the generated <strong>.qlr</strong> file in QGIS."] : []
            const listHtml = (items) => `<ul style="margin:0 0 1rem;padding-left:1.25rem;">${items.map(item => `<li>${item}</li>`).join("")}</ul>`
            const thematicHtml = hasLayers ? `
                    <p style="margin:0 0 1rem;">
                        All GIS layers use identical rating classes,
                        class breaks, colors, labels, and legends,
                        providing a consistent display across GIS platforms.
                    </p>
                    <div style="margin:0.5rem 0 0.75rem 1rem;padding:0.5rem 0.75rem;background-color:#f4f9f1;border-left:3px solid #7aa36b;">
                        ${arcgisItems.length ? `<p style="font-weight:700;margin:0 0 0.25rem;">ArcGIS Pro</p>${listHtml(arcgisItems)}` : ""}
                        ${qgisItems.length ? `<p style="font-weight:700;margin:0 0 0.25rem;">QGIS</p>${listHtml(qgisItems)}` : ""}
                    </div>` : `
                    <p style="margin:0 0 1rem;">
                        No thematic GIS map files were created for this rating.
                    </p>`
            // Short summary here; folder details go in the rating outputs accordion.
            // "Thematic GIS maps" is named only when layer files were actually created.
            const summaryText = hasLayers ? "Thematic GIS maps and rating table created." : "Rating table created."
            locations.innerHTML = `
                <p style="font-weight:700;font-size:1.4rem;margin:0.75rem 0 0.25rem;">
                    ${summaryText}
                </p>
            `
            const locationDetailsHtml = `
                    <p style="font-weight:700;margin:0 0 0.5rem;">Map and Table locations</p>
                    <ul style="margin:0 0 1rem;padding-left:1.25rem;">
                        ${hasLayers ? `
                        <li>Thematic maps are in the Maps ArcGIS and Maps QGIS folders beside:
                            <p style="margin:0.25rem 0 0.5rem 1rem;overflow-wrap:anywhere;">${escapeHtml(mapsDirectory)}</p>
                        </li>` : ""}
                        <li>Rating table is in the database:
                            <p style="margin:0.25rem 0 0 1rem;overflow-wrap:anywhere;">${escapeHtml(databasePath)}</p>
                        </li>
                    </ul>
            `

            this.loadingBar.insertAdjacentElement("afterend", locations)

            const accordion = document.createElement("div")
            accordion.id = "sdvRatingAccordion"

            Object.assign(accordion.style, {
                fontFamily: "inherit",
                fontSize: "1rem",
                margin: "0 auto",
                textAlign: "left",
                width: "90%"
            })

            accordion.innerHTML = `
                <h4 style="margin:0;">
                    <button
                        id="sdvRatingAccordionButton"
                        type="button"
                        aria-expanded="false"
                        aria-controls="sdvRatingAccordionBody"
                        style="align-items:center;background-color:#e7f4e4;
                            border:0;border-left:0.5rem solid #00a91c;
                            color:#1b1b1b;cursor:pointer;display:flex;
                            font-family:inherit;font-size:1.05rem;font-weight:700;
                            line-height:1.3;min-height:2.75rem;padding:0.65rem 1rem;
                            text-align:left;width:100%;">
                        <span>Click for information about rating outputs</span>
                        <span id="sdvRatingAccordionToggle" aria-hidden="true"
                            style="font-size:1.35rem;font-weight:400;
                                margin-left:auto;padding-left:1rem;">+</span>
                    </button>
                </h4>
                <div id="sdvRatingAccordionBody" hidden
                    style="background-color:#ffffff;
                        border:1px solid #b9d3b1;border-left:0.5rem solid #00a91c;color:#1b1b1b;
                        font-family:inherit;font-size:1rem;line-height:1.5;
                        margin:0.25rem 0 0 1.5rem;padding:1rem 1.5rem;text-align:left;">
                    ${locationDetailsHtml}
                    <p style="font-weight:700;margin:0 0 0.75rem;">
                        Thematic Maps
                    </p>
                    ${thematicHtml}
                    <p style="font-weight:700;margin:1.25rem 0 0.25rem;">
                        Rating Table
                    </p>
                    <p style="margin:0 0 0.5rem;">
                        A table named <strong>${escapeHtml(tableName)}</strong>
                        was created in the database. If a table with this name already existed, it was replaced.
                    </p>
                    <p style="font-weight:700;margin:0.5rem 0 0.25rem;">In the table:</p>
                    <div class="margin-left-1">
                        <p style="margin:0 0 0.5rem;">
                            <strong>${escapeHtml(ratingColumn)}</strong>: the final rating for each map unit,
                            after the aggregation method, rounding, and any null-rating replacement for this attribute.
                        </p>
                        <p style="margin:0 0 0.5rem;">
                            <strong>${escapeHtml(pctColumn)}</strong>: the percentage of map unit components used to generate
                            the rating. For example, if it says 80, then 80 percent of the map unit components were used to generate the rating.
                        </p>
                    </div>
                </div>
            `

            locations.insertAdjacentElement("afterend", accordion)

            // Advanced Output Options: a blue button beside "Return to Soil Data Viewer" that opens a pop-up.
            let buttonRow = document.getElementById("sdvResultButtonRow")
            if (!buttonRow) {
                buttonRow = document.createElement("div")
                buttonRow.id = "sdvResultButtonRow"
                Object.assign(buttonRow.style, {
                    display: "flex", justifyContent: "center", alignItems: "center",
                    flexWrap: "wrap", gap: "1rem", margin: "0.75rem auto 0"
                })
                this.button.parentElement.insertBefore(buttonRow, this.button)
                buttonRow.appendChild(this.button)
            }
            const advancedBlock = document.createElement("div")
            advancedBlock.id = "sdvAdvancedOutputsBlock"
            advancedBlock.innerHTML = `
                <button id="sdvAdvancedOutputsButton" type="button" class="usa-button" style="font-size:1.1rem;margin-top:0;">Advanced Output Options</button>
            `
            buttonRow.insertBefore(advancedBlock, this.button)

            const formatLabels = { csv: "CSV", txt: "Text", json: "JSON", xlsx: "Excel", shp: "Shapefile", tif: "Raster" }

            const openAdvancedOutputs = () => {
                document.getElementById("sdvAdvancedOutputsModal")?.remove()
                const modal = document.createElement("div")
                modal.id = "sdvAdvancedOutputsModal"
                modal.setAttribute("role", "dialog")
                modal.setAttribute("aria-modal", "true")
                modal.setAttribute("aria-labelledby", "sdvAdvancedOutputsTitle")
                Object.assign(modal.style, {
                    position: "fixed", top: "0", right: "0", bottom: "0", left: "0",
                    backgroundColor: "rgba(27, 27, 27, 0.55)", zIndex: "9000",
                    display: "flex", alignItems: "center", justifyContent: "center"
                })
                modal.innerHTML = `
                    <div style="background-color:#ffffff;padding:1.5rem 2rem;width:min(40rem, 92vw);max-height:90vh;overflow-y:auto;
                        border-top:0.5rem solid #005ea2;font-family:inherit;color:#1b1b1b;">
                        <h2 id="sdvAdvancedOutputsTitle" style="font-size:1.4rem;font-weight:700;margin:0 0 1rem;">Create Additional File Types For ${escapeHtml(ratingName)}</h2>
                        <p style="font-weight:700;margin:0 0 0.5rem;">Tabular</p>
                        <div class="usa-checkbox">
                            <input class="usa-checkbox__input" id="sdvExportCsv" type="checkbox" value="csv">
                            <label class="usa-checkbox__label" for="sdvExportCsv">Comma-separated values (.csv)</label>
                        </div>
                        <div class="usa-checkbox">
                            <input class="usa-checkbox__input" id="sdvExportXlsx" type="checkbox" value="xlsx">
                            <label class="usa-checkbox__label" for="sdvExportXlsx">Excel workbook (.xlsx)</label>
                        </div>
                        <div class="usa-checkbox">
                            <input class="usa-checkbox__input" id="sdvExportJson" type="checkbox" value="json">
                            <label class="usa-checkbox__label" for="sdvExportJson">JSON (.json)</label>
                        </div>
                        <div class="usa-checkbox">
                            <input class="usa-checkbox__input" id="sdvExportTxt" type="checkbox" value="txt">
                            <label class="usa-checkbox__label" for="sdvExportTxt">Tab-delimited text (.txt)</label>
                        </div>
                        <p style="font-weight:700;margin:0.75rem 0 0.5rem;">Spatial</p>
                        <div class="usa-checkbox">
                            <input class="usa-checkbox__input" id="sdvExportRaster" type="checkbox" value="tif">
                            <label class="usa-checkbox__label" for="sdvExportRaster">Raster (GeoTIFF with the rating in each cell)</label>
                        </div>
                        <div class="usa-checkbox">
                            <input class="usa-checkbox__input" id="sdvExportShp" type="checkbox" value="shp">
                            <label class="usa-checkbox__label" for="sdvExportShp">Shapefile (.shp, must be under 2 GB)</label>
                        </div>
                        <div class="usa-form padding-left-4" style="margin-top:0.75rem;">
                            <label class="usa-label" for="sdvExportCellSize">Override Cell Size:</label>
                            <div class="usa-input-group">
                                <input id="sdvExportCellSize" class="usa-input" type="number" min="0" step="any"
                                    aria-label="Override Cell Size in meters" placeholder="Input raster size" value="${inputCellSize ?? ""}" />
                                <div class="usa-input-suffix" aria-hidden="true">m</div>
                            </div>
                        </div>
                        <div style="display:flex;gap:0.75rem;flex-wrap:wrap;margin-top:1rem;">
                            <button id="sdvExportButton" type="button" class="usa-button" disabled>Create selected files</button>
                            <button id="sdvAdvancedOutputsClose" type="button" class="usa-button usa-button--outline">Close</button>
                        </div>
                        <div id="sdvExportStatus" role="status" aria-live="polite" style="margin-top:0.75rem;"></div>
                    </div>`
                document.body.appendChild(modal)

                const onKey = (keyEvent) => { if (keyEvent.key === "Escape") closeModal() }
                const closeModal = () => {
                    document.removeEventListener("keydown", onKey)
                    modal.remove()
                    advancedBlock.querySelector("#sdvAdvancedOutputsButton").focus()
                }
                document.addEventListener("keydown", onKey)
                modal.querySelector("#sdvAdvancedOutputsClose").addEventListener("click", closeModal)
                modal.querySelector("#sdvExportCsv").focus()

                const exportButton = modal.querySelector("#sdvExportButton")
                const exportStatus = modal.querySelector("#sdvExportStatus")
                const selectedFormats = () => Object.keys(formatLabels).filter(
                    (format) => modal.querySelector(`input[value="${format}"]`).checked
                )
                // Create stays greyed out until at least one file type is selected.
                modal.querySelectorAll('input[type="checkbox"]').forEach((box) => {
                    box.addEventListener("change", () => { exportButton.disabled = selectedFormats().length === 0 })
                })

                exportButton.addEventListener("click", async () => {
                    const formats = selectedFormats()
                    if (formats.length === 0) {
                        return
                    }
                    exportButton.disabled = true
                    exportStatus.textContent = ""
                    const cellSizeInput = modal.querySelector("#sdvExportCellSize").value
                    const cellSize = formats.includes("tif") && cellSizeInput !== "" ? Number(cellSizeInput) : null

                    // One job creates all the selected files. The panel blocks the page until it finishes.
                    const panel = SDVFunctions.showExportOverlay()
                    panel.setLabel(`Creating ${formats.map((format) => formatLabels[format]).join(", ")} files for ${ratingName}`)
                    panel.setProgress(0)
                    let cancelRequested = false
                    let jobId = null
                    panel.cancelButton.addEventListener("click", async () => {
                        // Close at once. The job stops in the background and removes the files it created.
                        cancelRequested = true
                        panel.close()
                        exportButton.disabled = selectedFormats().length === 0
                        exportStatus.textContent = "Cancelled. Files created in this run are being removed."
                        if (jobId) {
                            await SDVFunctions.cancelExportJob(jobId)
                        }
                    })
                    panel.cancelButton.focus()

                    const startResponse = await SDVFunctions.startExportJob(tableName, databasePath, formats, cellSize, ratingName)
                    if (!startResponse || !startResponse.status) {
                        panel.close()
                        exportStatus.textContent = `Could not start: ${startResponse?.errormessage ?? "unknown error"}`
                        exportButton.disabled = false
                        return
                    }
                    jobId = startResponse.jobid
                    if (cancelRequested) {
                        await SDVFunctions.cancelExportJob(jobId)
                    }

                    // Poll the job until it finishes or is cancelled.
                    let state = null
                    while (!cancelRequested) {
                        await SDVFunctions.waitMilliseconds(1000)
                        if (cancelRequested) {
                            break
                        }
                        state = await SDVFunctions.exportJobProgress(jobId)
                        if (!state || !state.status || state.jobstatus !== "running") {
                            break
                        }
                        if (state.current) {
                            panel.setLabel(`Creating ${formatLabels[state.current] ?? state.current} file for ${ratingName}`)
                        }
                        panel.setProgress(state.fraction)
                    }
                    if (cancelRequested) {
                        exportButton.disabled = false
                        return
                    }
                    panel.close()

                    if (state && state.jobstatus === "done") {
                        // Group the saved files by folder: each folder path is shown once, followed by its file names.
                        exportStatus.innerHTML = ""
                        const folders = new Map()
                        // A raster run writes one file per map unit zone, so each result can hold several paths.
                        const savedPaths = state.results.flatMap((result) => result.savelocations ?? (result.savelocation ? [result.savelocation] : []))
                        savedPaths.forEach((savedPath) => {
                            const slash = Math.max(savedPath.lastIndexOf("\\"), savedPath.lastIndexOf("/"))
                            const folder = savedPath.slice(0, slash)
                            if (!folders.has(folder)) {
                                folders.set(folder, [])
                            }
                            folders.get(folder).push(savedPath.slice(slash + 1))
                        })
                        folders.forEach((fileNames, folder) => {
                            const heading = document.createElement("p")
                            heading.style.cssText = "font-weight:700;margin:0.75rem 0 0.25rem;"
                            heading.textContent = "Files saved to:"
                            const path = document.createElement("p")
                            path.style.cssText = "margin:0 0 0.25rem;overflow-wrap:anywhere;"
                            path.textContent = folder
                            const list = document.createElement("ul")
                            list.style.cssText = "margin:0 0 0.5rem 1.25rem;"
                            fileNames.forEach((fileName) => {
                                const item = document.createElement("li")
                                item.textContent = fileName
                                list.appendChild(item)
                            })
                            exportStatus.append(heading, path, list)
                        })                    } else {
                        const failures = state?.results ?? []
                        const message = failures.map((result) => result.errormessage).filter(Boolean).join(" ") || state?.errormessage || "unknown error"
                        exportStatus.textContent = `Failed: ${message}`
                    }
                    exportButton.disabled = selectedFormats().length === 0
                })
            }
            advancedBlock.querySelector("#sdvAdvancedOutputsButton").addEventListener("click", openAdvancedOutputs)
            const accordionButton = accordion.querySelector(
                "#sdvRatingAccordionButton"
            )
            const accordionBody = accordion.querySelector(
                "#sdvRatingAccordionBody"
            )
            const accordionToggle = accordion.querySelector(
                "#sdvRatingAccordionToggle"
            )

            accordionButton.addEventListener("click", () => {
                const willExpand = (
                    accordionButton.getAttribute("aria-expanded") !== "true"
                )
                accordionButton.setAttribute(
                    "aria-expanded",
                    String(willExpand)
                )
                accordionBody.hidden = !willExpand
                accordionToggle.textContent = willExpand ? "−" : "+"
            })
        }

        Object.assign(this.button.style, {
            display: "block",
            fontFamily: "inherit",
            margin: "0"
        })

        this.button.focus()
    }
    closeLoadingScreen(itemToFocusId){
        this.parentDiv.setAttribute('aria-hidden', 'true')
        //this.backgroundScreen.setAttribute('aria-hidden', 'false')
        if(showSdvResultsFlag){
            this.displayRatingResultsBtn.setAttribute('aria-hidden', 'false')
            $(`#${this.resultsPage.id}, #${this.displayRatingResultsBtn.id}, #${this.parentDiv.id}`).toggle()
        }
        else{
            document.getElementById("homePageContainer").setAttribute('aria-hidden', 'false')
            $(`#homePageContainer, #${this.parentDiv.id}`).toggle()
        }
        if (itemToFocusId) {
            $(`#${itemToFocusId}`).focus()
        }
    }
}