export default class sdvAggregationParams{
    constructor(){
        this.attributename = ($("#aggregationName").text() === undefined ? null : $("#aggregationName").text())
        this.primaryconstraint = ($("#comboBoxInputFieldId").val() === undefined) ? null : $("#comboBoxInputFieldId").val() //Primary basic options
        //Check to see if either the dropdown or textbox exists. If textbox visible, take that value, otherwise, if dropdown visible, take that value
        this.secondaryconstraint = ($("#secondaryOptionTextId").val() === undefined && $("#secondaryConstraintDropdownId").val() === undefined) ? null :
            ($("#secondaryOptionTextId").is(":visible")) ? $("#secondaryOptionTextId").text() : $("#secondaryConstraintDropdownId").val() //Secondary basic options
        this.aggregationmethod = ($("#aggregationMethodDropdownId").val() === undefined) ? null : $("#aggregationMethodDropdownId").val().toLowerCase()
        this.componentpercentagecutoff = ($("#compPercentCutoffId").val() === undefined ? null :
            $("#compPercentCutoffId").val() === '') ? null : parseInt($("#compPercentCutoffId").val())
        this.tiebreakrule = ($("#tieBreakLower").is(":checked") === true) ? $("#tieBreakLower")[0].tieBreakValue : $("#tieBreakHigher")[0].tieBreakValue
        this.interpretnullsaszero = (($("#interpNullAsZerotrue").val() === undefined) ? false :
            ($("#interpNullAsZerotrue").is(":checked") === true) ? $("#interpNullAsZerotrue")[0].interpNullValue : $("#interpNullAsZerofalse")[0].interpNullValue) //Else grab the value of the radio buttons
        this.layers = ($("input:radio.layerOptions:checked").val() === undefined) ? null : $("input:radio.layerOptions:checked").val().toLowerCase()
        this.depthtop = (this.layers !== 'depth range') ? null : parseInt($("#topDepthInputId").val())
        this.depthbot = (this.layers !== 'depth range') ? null : parseInt($("#bottomDepthInputId").val())
        this.depthuom = (this.layers !== 'depth range') ? null : $("input:radio.depthRangeInputs:checked").val()
        this.monthbeg = ($("#beginningMonthDropdown").val() === undefined) ? null : $("#beginningMonthDropdown").val().toLowerCase()
        this.monthend = ($("#endingMonthDropdown").val() === undefined) ? null : $("#endingMonthDropdown").val().toLowerCase()
    }
}